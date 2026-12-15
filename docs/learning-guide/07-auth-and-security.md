# Auth and security
JWT bearer tokens verified on every request; row-level ownership enforced in code (`deps.owned`) and tested. Uploads: size limit, magic-byte check, sanitised filenames, storage-key traversal guard. Rate limiting (Redis or memory) per user for general, AI and upload buckets. Secrets only in env vars; prod refuses insecure config. See ARCHITECTURE §7 for the flow and trade-offs.
