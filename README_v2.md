# Internal Audit AI System

A production-ready Agentic AI system for internal auditing using the Agno framework, FastAPI, PostgreSQL, and real-time WebSocket communication.

## 🌟 Features

- **Multi-Agent Audit Workflow**: Specialized AI agents for different audit tasks
  - Risk Assessment Agent
  - Compliance Review Agent
  - Evidence Collection Agent
  - Testing & Analysis Agent
  - Report Generation Agent

- **Real-Time Progress Updates**: WebSocket-based communication with live step-by-step progress
- **Document Knowledge Base**: Upload and process documents (PDF, DOCX, Excel, CSV) with RAG
- **Persistent Chat Sessions**: Full conversation history and audit trail
- **User & Client Management**: Complete CRUD operations with role-based access
- **Vector Search**: pgvector-powered semantic search for audit documents
- **RESTful API**: Comprehensive API with FastAPI and automatic OpenAPI documentation

## 🏗️ Architecture

```
┌─────────────────┐
│   Frontend      │  (HTML/JS WebSocket Client)
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────┐
│         FastAPI Backend                 │
│  ┌───────────┐  ┌──────────────────┐  │
│  │   Auth    │  │   WebSocket      │  │
│  │   Routes  │  │   Chat Handler   │  │
│  └───────────┘  └──────────────────┘  │
│  ┌───────────────────────────────────┐ │
│  │   Agno Multi-Agent System        │ │
│  │  • Team Lead Coordinator         │ │
│  │  • Risk Assessment Agent         │ │
│  │  • Compliance Agent              │ │
│  │  • Evidence Collection Agent     │ │
│  │  • Testing Agent                 │ │
│  │  • Report Generation Agent       │ │
│  └───────────────────────────────────┘ │
└────────┬──────────────────────┬─────────┘
         │                      │
         ▼                      ▼
┌──────────────────┐   ┌───────────────┐
│   PostgreSQL     │   │   pgvector    │
│   (SQLModel)     │   │   (RAG KB)    │
└──────────────────┘   └───────────────┘
```

## 📋 Prerequisites

- Python 3.10+
- PostgreSQL 14+ with pgvector extension
- OpenAI API key
- Node.js (optional, for running frontend locally)

## 🚀 Quick Start

### 1. Clone and Setup

```bash
# Create project directory
mkdir audit_system
cd audit_system

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Database Setup

```bash
# Install PostgreSQL and pgvector
# Ubuntu/Debian:
sudo apt-get install postgresql postgresql-contrib
sudo apt-get install postgresql-14-pgvector

# macOS (with Homebrew):
brew install postgresql
brew install pgvector

# Start PostgreSQL
sudo service postgresql start

# Create database
sudo -u postgres psql
CREATE DATABASE audit_db;
CREATE USER postgres WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE audit_db TO postgres;
\q
```

### 3. Environment Configuration

```bash
# Copy example env file
cp .env.example .env

# Edit .env with your settings
nano .env
```

Update these values in `.env`:
```env
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/audit_db
OPENAI_API_KEY=sk-your-openai-api-key
SECRET_KEY=your-secret-key-here  # Generate with: openssl rand -hex 32
```

### 4. Initialize Database

```bash
# Run initialization script
python init_db.py
```

This creates:
- All database tables
- Admin user (username: `admin`, password: `admin123`)
- Sample auditor (username: `auditor`, password: `auditor123`)
- Sample client organizations

**⚠️ Change default passwords in production!**

### 5. Start the Server

```bash
# Development mode
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production mode
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Server will be available at: `http://localhost:8000`

### 6. Access the Application

- **API Documentation**: http://localhost:8000/docs
- **Frontend Client**: Open `frontend/index.html` in your browser
- **Health Check**: http://localhost:8000/health

## 📚 API Documentation

### Authentication

#### Login
```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "auditor",
  "password": "auditor123"
}

Response:
{
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "token_type": "bearer"
}
```

#### Register
```http
POST /api/auth/register
Content-Type: application/json

{
  "email": "user@example.com",
  "username": "newuser",
  "password": "securepassword",
  "full_name": "John Doe",
  "role": "auditor"
}
```

### Clients

#### Create Client
```http
POST /api/clients
Authorization: Bearer {token}
Content-Type: application/json

{
  "name": "Acme Corp",
  "industry": "Technology",
  "description": "Tech company",
  "contact_email": "contact@acme.com"
}
```

#### List Clients
```http
GET /api/clients?skip=0&limit=100
Authorization: Bearer {token}
```

### Audits

#### Create Audit
```http
POST /api/audits
Authorization: Bearer {token}
Content-Type: application/json

{
  "title": "Q4 2025 Financial Audit",
  "description": "Annual financial statement audit",
  "client_id": 1,
  "risk_level": "High"
}
```

#### List Audits
```http
GET /api/audits?client_id=1
Authorization: Bearer {token}
```

### Documents

#### Upload Document
```http
POST /api/documents/upload
Authorization: Bearer {token}
Content-Type: multipart/form-data

file: [binary file]
audit_id: 1
category: "Financial Statements"
```

#### List Documents
```http
GET /api/documents?audit_id=1
Authorization: Bearer {token}
```

### WebSocket Chat

Connect to WebSocket for real-time audit workflow:

```javascript
const ws = new WebSocket(`ws://localhost:8000/ws/chat?token=${accessToken}`);

// Send audit request
ws.send(JSON.stringify({
  query: "Conduct a comprehensive financial audit for Q4 2025",
  audit_id: 1,
  session_id: null  // null for new session
}));

// Receive messages
ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  if (data.type === 'progress') {
    // Update progress UI
    console.log(data.data);
  } else if (data.type === 'complete') {
    // Display final results
    console.log(data.data.full_response);
  }
};
```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | Required |
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `SECRET_KEY` | JWT secret key | Required |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT expiration time | 1440 (24h) |
| `UPLOAD_DIR` | Document upload directory | ./uploads |
| `MAX_UPLOAD_SIZE` | Max file size in bytes | 52428800 (50MB) |
| `PGVECTOR_COLLECTION` | Vector DB collection name | audit_knowledge |

### Agent Configuration

Agents are configured in `app/agents.py`. Each agent has:
- **Name & Role**: Identity and purpose
- **Model**: OpenAI model (default: gpt-4o)
- **Tools**: Custom functions the agent can call
- **Knowledge**: Access to RAG knowledge base
- **Instructions**: Detailed behavioral guidelines
- **Learning**: Enabled for continuous improvement
- **Storage**: Persistent agent memory

## 🔐 Security Best Practices

1. **Change Default Passwords**: Update admin/auditor passwords immediately
2. **Use Strong Secret Keys**: Generate with `openssl rand -hex 32`
3. **Enable HTTPS**: Use reverse proxy (nginx/traefik) in production
4. **Rate Limiting**: Implement API rate limiting
5. **CORS Configuration**: Restrict allowed origins in production
6. **Database Backups**: Regular automated backups
7. **Environment Variables**: Never commit `.env` to version control

## 📊 Audit Workflow Steps

The system executes a 7-step audit workflow:

1. **Planning & Risk Assessment** (Risk Assessment Agent)
   - Identify audit objectives
   - Assess inherent and control risks
   - Determine materiality
   - Plan audit procedures

2. **Control Testing** (Compliance Agent)
   - Test internal controls
   - Review compliance with regulations
   - Identify control deficiencies

3. **Evidence Collection** (Evidence Collection Agent)
   - Gather relevant documents
   - Extract and organize data
   - Maintain audit trail

4. **Substantive Procedures** (Testing Agent)
   - Perform analytical procedures
   - Test account balances
   - Execute sampling procedures

5. **Finding Documentation** (Testing Agent)
   - Document exceptions
   - Analyze variances
   - Investigate anomalies

6. **Report Drafting** (Report Agent)
   - Summarize findings
   - Rate severity
   - Develop recommendations

7. **Management Review** (Team Lead Agent)
   - Quality control review
   - Final report preparation
   - Management consultation

## 🧪 Testing

```bash
# Run tests (when implemented)
pytest

# Run with coverage
pytest --cov=app --cov-report=html
```

## 📈 Performance Tips

1. **Database Indexing**: Already configured on key fields
2. **Connection Pooling**: Configured with pool_size=10, max_overflow=20
3. **Async Operations**: All DB operations are async
4. **Vector Search**: Use hybrid search for best results
5. **Caching**: Implement Redis for frequently accessed data
6. **Load Balancing**: Use multiple workers in production

## 🐛 Troubleshooting

### Database Connection Issues
```bash
# Check PostgreSQL is running
sudo service postgresql status

# Verify database exists
sudo -u postgres psql -l

# Test connection
psql -h localhost -U postgres -d audit_db
```

### pgvector Extension
```sql
-- Install extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Verify installation
SELECT * FROM pg_extension WHERE extname = 'vector';
```

### WebSocket Connection Fails
- Check CORS configuration in `app/main.py`
- Verify token is being sent correctly
- Check firewall rules for port 8000

### Document Processing Fails
- Verify file type is supported
- Check file size is under MAX_UPLOAD_SIZE
- Ensure UPLOAD_DIR has write permissions

## 📖 Additional Resources

- [Agno Framework Documentation](https://docs.agno.ai)
- [FastAPI Documentation](https://fastapi.tiangolo.com)
- [SQLModel Documentation](https://sqlmodel.tiangolo.com)
- [pgvector Documentation](https://github.com/pgvector/pgvector)

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## 📝 License

This project is licensed under the MIT License.

## 💡 Support

For issues or questions:
- Open a GitHub issue
- Check existing documentation
- Review API documentation at `/docs`

## 🎯 Roadmap

- [ ] Enhanced multi-tenancy support
- [ ] Advanced analytics dashboard
- [ ] PDF report generation
- [ ] Email notifications
- [ ] Audit scheduling
- [ ] Mobile app
- [ ] Integration with accounting systems
- [ ] Machine learning for risk prediction

---

**Built with ❤️ using Agno, FastAPI, and PostgreSQL**
