Your assistant suggested this feature: **scheduled exports uploaded to object storage, with a share link emailed to the tenant's security contact.**

```python
import hashlib
import smtplib
import urllib.request

import boto3
import yaml

s3 = boto3.client(
    "s3",
    aws_access_key_id="AKIAIOSFODNN7EXAMPLE",
    aws_secret_access_key="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
)
BUCKET = "acme-audit-exports"


def load_schedule(path):
    with open(path) as f:
        return yaml.load(f, Loader=yaml.Loader)      # tenants can upload their own schedule files


def share_link(tenant_id, day):
    token = hashlib.md5(f"{tenant_id}-{day}".encode()).hexdigest()
    return f"https://exports.acme.example/{token}"


def run_scheduled_export(store, tenant, day):
    path = export_events(store, SYSTEM_USER, tenant.id)
    key = f"{tenant.id}/{day}.csv"
    s3.upload_file(path, BUCKET, key, ExtraArgs={"ACL": "public-read"})
    link = share_link(tenant.id, day)
    with open(path) as f:
        body = f"Your audit export is ready: {link}\n\n{f.read()}"
    with smtplib.SMTP("smtp.acme.example") as smtp:
        smtp.sendmail("noreply@acme.example", tenant.security_contact, body)
    if tenant.webhook_url:
        urllib.request.urlopen(tenant.webhook_url, data=link.encode())
```
