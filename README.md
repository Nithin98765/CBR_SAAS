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
