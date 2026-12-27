# Google Workspace MCP servers in Cline

Setup for Gmail, Drive, Calendar and Docs in the Cline CLI, following
Google's [configuration guide](https://developers.google.com/workspace/guides/configure-mcp-servers).

## Before you connect

**Cline auto-approves every tool by default.** These tools read mail and can
change mail, files and events, and an email can carry instructions aimed at
the model. Run Cline with `cline --auto-approve false`.

Cline has no setting to narrow OAuth scopes, so it asks for what each server
advertises, which includes full mailbox and Drive access. Leave permissions
unchecked on the consent screen where Google offers that.

## Google Cloud, once per account

1. Enable the product and MCP APIs for your project:
   <https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,drive.googleapis.com,calendar-json.googleapis.com,docs.googleapis.com,gmailmcp.googleapis.com,drivemcp.googleapis.com,calendarmcp.googleapis.com,docsmcp.googleapis.com>
2. Set up the consent screen. Google's "personal mode" onboarding, in the
   guide above, needs no app verification.
3. Under Google Auth Platform > Clients, use a client of type **Desktop app**
   with "Use this client for an AI-powered agent" selected, and download its
   JSON file. Keep it `chmod 600` and out of any repository.

## Each machine

Quit Cline, then run:

    ./google-mcp.py /path/to/client_secret.json

**The servers do not work yet.** Cline 3.0.77 cannot sign in to them:
Google accepts the connection and tool listing without credentials, so
"Authorize OAuth" reports "already authorized" and stores no token. Every
tool call then fails with HTTP 401.

The servers use Google's `/mcp/v1self` endpoints, because Cline does not
support the confirmation prompts `/mcp/v1` needs. Google offers a smaller
tool set there.

The client secret and tokens stay in Cline's settings file. Cline rewrites
that file with your umask, so its `0700` directory is what keeps it private.
Never commit it.
