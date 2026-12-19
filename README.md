# Busenaz Tekstil Professional Web ERP (starter)

Responsive browser app: desktop, tablet and mobile. Flask + SQLAlchemy + SQLite locally or PostgreSQL in cloud. Customer/product editing, order create/edit, payment capture, customer ledger, CSV report, printable order form, login and password change.

## Local run (Windows)
1. Install Python 3.11+.
2. Open terminal in this folder and run `python -m venv .venv`
3. `.venv\Scripts\activate`
4. `pip install -r requirements.txt`
5. İlk açılış için varsayılan giriş BUSENAZ / 3744 olarak ayarlanmıştır. Güvenlik için canlı internete açmadan önce güçlü bir şifre belirleyin.
6. `python app.py` then open http://localhost:5000

Varsayılan giriş: kullanıcı BUSENAZ, şifre 3744. Bu şifre kolay tahmin edilir; internete açmadan önce değiştirmeniz önemlidir.

## Internet/mobile deployment
Deploy on a web hosting service with persistent PostgreSQL. `render.yaml` is a deployment blueprint; configure `ADMIN_PASSWORD` as a secret during deployment. After deployment, use the HTTPS URL from any device browser. Never expose SQLite on ephemeral cloud storage for production. Turn on DB backups and keep the admin password private.

## Notes
This is a starter application, not a certified accounting/ERP product. Test with sample records before business-critical use. VAT/report/accounting conventions must be confirmed with your accountant. HTTPS, backups, secret management and database access controls are required for production. Add staff accounts/roles and audit logs before multi-staff use.
