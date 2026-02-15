"""
Database initialization and seeding script
Run this to set up the database with initial data
"""
import asyncio
from sqlmodel import select
from app.database import init_db, get_async_session
from app.models import User, Client, UserRole
from app.auth import get_password_hash
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_admin_user():
    """Create default admin user"""
    async for session in get_async_session():
        try:
            # Check if admin exists
            result = await session.execute(
                select(User).where(User.username == "admin")
            )
            existing_admin = result.scalar_one_or_none()
            
            if existing_admin:
                logger.info("Admin user already exists")
                return
            
            # Create admin user
            admin = User(
                email="admin@auditai.com",
                username="admin",
                hashed_password=get_password_hash("admin123"),  # Change this!
                full_name="System Administrator",
                role=UserRole.ADMIN,
                is_active=True
            )
            
            session.add(admin)
            await session.commit()
            await session.refresh(admin)
            
            logger.info(f"✅ Admin user created: {admin.username}")
            logger.info(f"   Email: {admin.email}")
            logger.info(f"   Password: admin123 (CHANGE THIS!)")
            
        except Exception as e:
            logger.error(f"Error creating admin user: {e}")
            raise


async def create_sample_auditor():
    """Create sample auditor user"""
    async for session in get_async_session():
        try:
            # Check if auditor exists
            result = await session.execute(
                select(User).where(User.username == "auditor")
            )
            existing_auditor = result.scalar_one_or_none()
            
            if existing_auditor:
                logger.info("Auditor user already exists")
                return
            
            # Create auditor user
            auditor = User(
                email="auditor@auditai.com",
                username="auditor",
                hashed_password=get_password_hash("auditor123"),
                full_name="John Auditor",
                role=UserRole.AUDITOR,
                is_active=True
            )
            
            session.add(auditor)
            await session.commit()
            await session.refresh(auditor)
            
            logger.info(f"✅ Auditor user created: {auditor.username}")
            logger.info(f"   Email: {auditor.email}")
            logger.info(f"   Password: auditor123")
            
        except Exception as e:
            logger.error(f"Error creating auditor user: {e}")
            raise


async def create_sample_clients():
    """Create sample client organizations"""
    async for session in get_async_session():
        try:
            # Check if clients exist
            result = await session.execute(select(Client))
            existing_clients = result.scalars().all()
            
            if existing_clients:
                logger.info("Sample clients already exist")
                return
            
            # Create sample clients
            clients_data = [
                {
                    "name": "TechCorp Industries",
                    "industry": "Technology",
                    "description": "Leading software development company",
                    "contact_email": "finance@techcorp.com",
                    "contact_phone": "+1-555-0101",
                    "address": "123 Tech Street, Silicon Valley, CA 94000"
                },
                {
                    "name": "FinServ Global",
                    "industry": "Financial Services",
                    "description": "International banking and investment firm",
                    "contact_email": "audit@finserv.com",
                    "contact_phone": "+1-555-0102",
                    "address": "456 Wall Street, New York, NY 10005"
                },
                {
                    "name": "HealthFirst Medical",
                    "industry": "Healthcare",
                    "description": "Multi-specialty healthcare provider",
                    "contact_email": "admin@healthfirst.com",
                    "contact_phone": "+1-555-0103",
                    "address": "789 Medical Plaza, Boston, MA 02101"
                }
            ]
            
            for client_data in clients_data:
                client = Client(**client_data)
                session.add(client)
            
            await session.commit()
            logger.info(f"✅ Created {len(clients_data)} sample clients")
            
        except Exception as e:
            logger.error(f"Error creating sample clients: {e}")
            raise


async def main():
    """Main initialization function"""
    logger.info("=" * 60)
    logger.info("Initializing Internal Audit AI System Database")
    logger.info("=" * 60)
    
    try:
        # Initialize database
        logger.info("Step 1: Creating database tables...")
        await init_db()
        logger.info("✅ Database tables created")
        
        # Create admin user
        logger.info("\nStep 2: Creating admin user...")
        await create_admin_user()
        
        # Create sample auditor
        logger.info("\nStep 3: Creating sample auditor...")
        await create_sample_auditor()
        
        # Create sample clients
        logger.info("\nStep 4: Creating sample clients...")
        await create_sample_clients()
        
        logger.info("\n" + "=" * 60)
        logger.info("✅ Database initialization completed successfully!")
        logger.info("=" * 60)
        logger.info("\n📝 Default Credentials:")
        logger.info("   Admin: admin / admin123")
        logger.info("   Auditor: auditor / auditor123")
        logger.info("\n⚠️  Please change these passwords in production!")
        logger.info("\n🚀 Start the server with: uvicorn app.main:app --reload")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"\n❌ Error during initialization: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
