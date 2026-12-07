import os
import tempfile

# Keep the audit log out of the repo during tests.
os.environ.setdefault("AUDIT_LOG", os.path.join(tempfile.mkdtemp(), "audit.log"))
