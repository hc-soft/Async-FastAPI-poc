
"""
app.helpers.config
------------------

Configuration management.
Loads settings from environment variables or Google Secret Manager.
"""

import os
from typing import Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load .env if present (local)
load_dotenv()


class Settings(BaseSettings):
    """ Application configuration settings """
    ENV: str = os.getenv("ENV", "local")
    DATABASE_URL: Optional[str] = None
    GOOGLE_APPLICATION_CREDENTIALS: Optional[str]=None

    def load_database_url(self):
        """  Load DATABASE_URL based on environment """
        if self.ENV == "cloud" and not os.getenv("DATABASE_URL"):
            # Not injected by the deployment (GitHub Secret): read it from Google Secret Manager
            from google.cloud import secretmanager
            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{os.getenv('GCP_PROJECT_ID')}/secrets/DATABASE_URL/versions/latest"
            response = client.access_secret_version(name=name)
            self.DATABASE_URL = response.payload.data.decode("UTF-8")
            if self.DATABASE_URL is None:
                raise ValueError("DATABASE_URL secret must be set in cloud environment")
        else:
            # Local, or injected at deployment time from a GitHub Secret
            self.DATABASE_URL = os.getenv("DATABASE_URL")
            if self.DATABASE_URL is None:
                raise ValueError("DATABASE_URL must be set")

    def load_google_application_credentials(self):
        """  Load Google Application Credentials on environment """
        if self.ENV == "cloud" and os.getenv("USE_SECRET_MANAGER_CREDENTIALS") == "true":
            # Optional: on Cloud Run the service identity is normally enough (no key file needed)
            from google.cloud import secretmanager
            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{os.getenv('GCP_PROJECT_ID')}/secrets/GOOGLE_APPLICATION_CREDENTIALS/versions/latest"
            response = client.access_secret_version(name=name)
            self.GOOGLE_APPLICATION_CREDENTIALS = response.payload.data.decode("UTF-8")
            if self.GOOGLE_APPLICATION_CREDENTIALS is None:
                raise ValueError("GOOGLE_APPLICATION_CREDENTIALS secret must be set in cloud environment")
        else:
            # Local : optional, only needed to call Cloud Tasks / Cloud Storage from a workstation.
            # Without it, async jobs run in-process (FastAPI BackgroundTasks).
            self.GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

settings = Settings()
settings.load_database_url()
settings.load_google_application_credentials()
