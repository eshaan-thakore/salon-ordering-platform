import os
from datetime import timedelta
from dotenv import load_dotenv
 
load_dotenv()
 
class Config:
    SECRET_KEY      = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    DATABASE        = os.path.join("instance", "app.db")
 
    # Resend email
    RESEND_API_KEY  = os.getenv("RESEND_API_KEY", "")
    GM_EMAIL        = os.getenv("GM_EMAIL", "")
    MAIL_FROM       = os.getenv("MAIL_FROM", "orders@resend.dev")
 
    # Admin auth — credentials live only in environment variables
    ADMIN_USERNAME      = os.getenv("ADMIN_USERNAME", "")
    ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
 
    # Session expires after 6 hours
    PERMANENT_SESSION_LIFETIME = timedelta(hours=6)

    # Session cookie hardening. Lax stops other sites from sending the admin
    # cookie with their own form posts. Secure is on whenever the app runs on
    # Railway (DATABASE_URL set), so local http development still works.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE   = bool(os.getenv("DATABASE_URL"))
    