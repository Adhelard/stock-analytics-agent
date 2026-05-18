import logging
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError, DBAPIError

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_url: str):
        """
        Inisialisasi koneksi database.
        Contoh db_url: 'postgresql://postgre:1502@localhost:5432/stock_db'
        """
        try:
            # echo=False agar log tidak terlalu kotor oleh raw SQL di production
            self.engine = create_engine(db_url, echo=False, pool_pre_ping=True)
            self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
            logger.info("Berhasil menginisialisasi engine database PostgreSQL.")
        except DBAPIError as e:
            logger.error(f"Error pada level DBAPI saat inisialisasi: {e}")
            raise
        except Exception as e:
            logger.error(f"Error tidak terduga saat inisialisasi database: {e}")
            raise

    def init_db(self):
        """Membuat seluruh tabel yang terdefinisi di skema Base."""
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("Skema tabel berhasil dibuat/diverifikasi di database.")
        except SQLAlchemyError as e:
            logger.error(f"Gagal membuat skema tabel: {e}")
            raise

    @contextmanager
    def get_session(self):
        """
        Context manager untuk menghandle database session.
        Secara otomatis melakukan commit jika berhasil, rollback jika gagal,
        dan selalu menutup session di akhir blok.
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except SQLAlchemyError as e:
            session.rollback()
            logger.error(f"Transaksi database gagal, melakukan rollback. Detail: {e}")
            raise
        finally:
            session.close()