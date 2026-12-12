# Backend deployment notes

## Persistent advertisement images

The backend uses local storage during development. For persistent production
uploads, create an R2 bucket, an R2 API token with Object Read & Write access to
that bucket, and connect a public custom domain to the bucket. Add these values
to the backend service's environment (Render: **Environment**):

```text
R2_ACCOUNT_ID=<Cloudflare account ID>
R2_ACCESS_KEY_ID=<R2 token access key ID>
R2_SECRET_ACCESS_KEY=<R2 token secret access key>
R2_BUCKET_NAME=<bucket name>
R2_PUBLIC_DOMAIN=<custom domain, such as images.example.com>
```

The backend enables R2 storage only when all five values are set. Never commit
the access key or secret to source control, and do not put them in frontend
configuration. Cloudflare's `r2.dev` URL is rate-limited and intended for
development; use a custom domain for production.

Existing image files are not copied automatically. Any older files still
available on the server must be migrated before they are removed; files already
lost from an ephemeral filesystem need to be uploaded again.

## Admin moderation panel

The admin frontend uses a dedicated staff login endpoint and these moderation
endpoints:

- `POST /api/auth/admin-login/` for staff-only JWT sign-in.
- `GET /api/advertisements/admin/` to load the moderation queue.
- `PATCH /api/advertisements/admin/<id>/moderation/` to approve, reject, pause,
  or return an ad to pending.

Only Django staff users can use the moderation endpoints. Create a superuser
from the backend environment with:

```bash
python manage.py createsuperuser
```

The command prompts for the mobile number, name, email, and password. A
superuser is active, staff, and mobile-verified, so it can sign in to the admin
console directly.

For the deployed admin site, add its exact origin to the backend Render
environment variable `CORS_ALLOWED_ORIGINS`. Keep the user site origin there as
well, comma-separated, for example:

```text
CORS_ALLOWED_ORIGINS=https://your-admin-site.onrender.com,https://your-user-site.onrender.com
```

After changing the backend environment, redeploy the backend service.
