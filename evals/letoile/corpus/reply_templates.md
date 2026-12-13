# Reply templates by error code

## invalid_app

Subject: Your 400 invalid_app errors

Hello {name},

Your gateway is sending data with an app that is shared across several workspaces. Since our update on {release_date}, these requests are rejected. We have enabled a setting on your account that accepts them again; it takes effect within 5 minutes. Your gateway keeps 72 hours of data, so you can resend the rejected batches and nothing is lost. A permanent fix ships on {fix_date}.

{signature}

## key_revoked

Hello {name}, your API key was rotated. Please create a new key in Dashboard > Settings > API keys and update your gateway.
