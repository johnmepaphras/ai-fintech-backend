import os
import logging
from typing import List, Optional
from pathlib import Path
import pypdf
from docx import Document as DocxDocument
import pandas as pd
from sqlmodel import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Document
from app.config import get_settings
from agno.vectordb import PgVector
import hashlib

settings = get_settings()
logger = logging.getLogger(__name__)


class DocumentProcessor:
    """Process and ingest documents into the knowledge base"""
    
    def __init__(self):
        self.upload_dir = Path(settings.UPLOAD_DIR)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        
        self.vector_db = PgVector(
            collection=settings.PGVECTOR_COLLECTION,
            db_url=settings.DATABASE_URL,
            search_type="hybrid"
        )
    
    async def save_uploaded_file(
        self,
        file_content: bytes,
        filename: str,
        audit_id: Optional[int] = None
    ) -> Path:
        """Save uploaded file to disk"""
        # Create subdirectory for audit if provided
        if audit_id:
            file_dir = self.upload_dir / f"audit_{audit_id}"
        else:
            file_dir = self.upload_dir / "general"
        
        file_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate unique filename to avoid conflicts
        file_hash = hashlib.md5(file_content).hexdigest()[:8]
        safe_filename = f"{file_hash}_{filename}"
        file_path = file_dir / safe_filename
        
        # Write file
        with open(file_path, "wb") as f:
            f.write(file_content)
        
        logger.info(f"File saved: {file_path}")
        return file_path
    
    def extract_text_from_pdf(self, file_path: Path) -> str:
        """Extract text from PDF file"""
        try:
            text_content = []
            with open(file_path, "rb") as f:
                pdf_reader = pypdf.PdfReader(f)
                for page in pdf_reader.pages:
                    text_content.append(page.extract_text())
            
            return "\n\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting PDF text: {e}")
            raise
    
    def extract_text_from_docx(self, file_path: Path) -> str:
        """Extract text from DOCX file"""
        try:
            doc = DocxDocument(file_path)
            text_content = []
            
            for para in doc.paragraphs:
                if para.text.strip():
                    text_content.append(para.text)
            
            # Extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text for cell in row.cells])
                    text_content.append(row_text)
            
            return "\n\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting DOCX text: {e}")
            raise
    
    def extract_text_from_excel(self, file_path: Path) -> str:
        """Extract text from Excel file"""
        try:
            # Read all sheets
            excel_file = pd.ExcelFile(file_path)
            text_content = []
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                text_content.append(f"Sheet: {sheet_name}\n")
                text_content.append(df.to_string())
                text_content.append("\n")
            
            return "\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting Excel text: {e}")
            raise
    
    def extract_text_from_csv(self, file_path: Path) -> str:
        """Extract text from CSV file"""
        try:
            df = pd.read_csv(file_path)
            return df.to_string()
        except Exception as e:
            logger.error(f"Error extracting CSV text: {e}")
            raise
    
    def extract_text_from_txt(self, file_path: Path) -> str:
        """Extract text from TXT file"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error extracting TXT text: {e}")
            raise
    
    def extract_text(self, file_path: Path, file_type: str) -> str:
        """Extract text from file based on type"""
        extractors = {
            "pdf": self.extract_text_from_pdf,
            "docx": self.extract_text_from_docx,
            "doc": self.extract_text_from_docx,
            "xlsx": self.extract_text_from_excel,
            "xls": self.extract_text_from_excel,
            "csv": self.extract_text_from_csv,
            "txt": self.extract_text_from_txt
        }
        
        extractor = extractors.get(file_type.lower())
        if not extractor:
            raise ValueError(f"Unsupported file type: {file_type}")
        
        return extractor(file_path)
    
    def chunk_text(self, text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
        """Split text into overlapping chunks"""
        chunks = []
        start = 0
        text_length = len(text)
        
        while start < text_length:
            end = start + chunk_size
            chunk = text[start:end]
            
            # Try to end at a sentence boundary
            if end < text_length:
                last_period = chunk.rfind(".")
                last_newline = chunk.rfind("\n")
                boundary = max(last_period, last_newline)
                
                if boundary > chunk_size * 0.5:  # At least half the chunk
                    chunk = chunk[:boundary + 1]
                    end = start + boundary + 1
            
            chunks.append(chunk.strip())
            start = end - overlap
        
        return chunks
    
    async def ingest_document(
        self,
        document: Document,
        session: AsyncSession
    ) -> List[str]:
        """Process and ingest document into vector database"""
        try:
            file_path = Path(document.file_path)
            
            # Extract text
            logger.info(f"Extracting text from {document.filename}")
            text = self.extract_text(file_path, document.file_type)
            
            if not text or len(text.strip()) < 10:
                raise ValueError("Extracted text is empty or too short")
            
            # Chunk text
            chunks = self.chunk_text(text)
            logger.info(f"Created {len(chunks)} chunks from {document.filename}")
            
            # Prepare documents for vector DB
            vector_docs = []
            for i, chunk in enumerate(chunks):
                vector_docs.append({
                    "content": chunk,
                    "metadata": {
                        "document_id": document.id,
                        "filename": document.filename,
                        "file_type": document.file_type,
                        "audit_id": document.audit_id,
                        "category": document.category,
                        "chunk_index": i,
                        "total_chunks": len(chunks)
                    }
                })
            
            # Add to vector database
            logger.info(f"Adding {len(vector_docs)} chunks to vector database")
            vector_ids = []
            
            for doc in vector_docs:
                # The PgVector will handle embedding generation
                result = self.vector_db.upsert(
                    documents=[doc["content"]],
                    ids=[f"{document.id}_chunk_{doc['metadata']['chunk_index']}"],
                    metadatas=[doc["metadata"]]
                )
                vector_ids.extend(result)
            
            # Update document status
            document.is_processed = True
            document.processing_status = "success"
            document.vector_ids = vector_ids
            document.metadata["chunks_count"] = len(chunks)
            document.metadata["text_length"] = len(text)
            
            session.add(document)
            await session.commit()
            
            logger.info(f"Successfully ingested document {document.filename}")
            return vector_ids
            
        except Exception as e:
            logger.error(f"Error ingesting document {document.filename}: {e}")
            document.is_processed = False
            document.processing_status = f"error: {str(e)}"
            session.add(document)
            await session.commit()
            raise
    
    async def search_documents(
        self,
        query: str,
        audit_id: Optional[int] = None,
        limit: int = 5
    ) -> List[dict]:
        """Search documents in vector database"""
        try:
            # Build filter
            filter_dict = {}
            if audit_id:
                filter_dict["audit_id"] = audit_id
            
            # Search
            results = self.vector_db.search(
                query=query,
                limit=limit,
                filters=filter_dict if filter_dict else None
            )
            
            return results
        except Exception as e:
            logger.error(f"Error searching documents: {e}")
            return []
    
    async def delete_document(
        self,
        document: Document,
        session: AsyncSession
    ):
        """Delete document and its vectors"""
        try:
            # Delete from vector database
            if document.vector_ids:
                for vector_id in document.vector_ids:
                    self.vector_db.delete(ids=[vector_id])
            
            # Delete file from disk
            file_path = Path(document.file_path)
            if file_path.exists():
                file_path.unlink()
            
            # Delete from database
            await session.delete(document)
            await session.commit()
            
            logger.info(f"Successfully deleted document {document.filename}")
        except Exception as e:
            logger.error(f"Error deleting document: {e}")
            raise


# Singleton instance
_document_processor = None


def get_document_processor() -> DocumentProcessor:
    """Get or create document processor singleton"""
    global _document_processor
    if _document_processor is None:
        _document_processor = DocumentProcessor()
    return _document_processor
