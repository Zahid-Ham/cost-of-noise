# Grafana MCP (`mcp-grafana`) Setup Guide

This project integrates the official [grafana/mcp-grafana](https://github.com/grafana/mcp-grafana) MCP server against the local Grafana stack (`http://localhost:3000`).

## 1. Prerequisites
- Docker Desktop running with the `cost-of-noise` stack up (`http://localhost:3000`).
- Pinned official image:
  ```powershell
  docker pull mcp/grafana@sha256:9362bcf6aa0e44e61f645b905cec03fb346a946a34a4dafecd7f3e28d3724014
  ```

## 2. Create a Dedicated Read-Only Service Account
Create a `Viewer` service account in Grafana (`Administration -> Users and access -> Service accounts`) named `kuberpay-mcp-readonly`, generate a token, and store it in your git-ignored `.env`:
```env
GRAFANA_SERVICE_ACCOUNT_TOKEN=<your-viewer-token>
```
*(Never commit `.env` or tokens to GitHub.)*

## 3. Antigravity MCP Configuration (`mcp_config.json`)
Add the following entry to `C:\Users\<user>\.gemini\config\mcp_config.json` (replacing `<your-viewer-token>` locally):

```json
{
  "mcpServers": {
    "grafana": {
      "command": "C:\\Users\\<user>\\AppData\\Local\\Programs\\DockerDesktop\\resources\\bin\\docker.exe",
      "args": [
        "run", "--rm", "-i",
        "--add-host=host.docker.internal:host-gateway",
        "-e", "GRAFANA_URL",
        "-e", "GRAFANA_SERVICE_ACCOUNT_TOKEN",
        "mcp/grafana@sha256:9362bcf6aa0e44e61f645b905cec03fb346a946a34a4dafecd7f3e28d3724014",
        "-t", "stdio"
      ],
      "env": {
        "GRAFANA_URL": "http://host.docker.internal:3000",
        "GRAFANA_SERVICE_ACCOUNT_TOKEN": "<your-viewer-token>"
      }
    }
  }
}
```
Restart Antigravity (or inspect **Additional Options (...) > MCP Servers**) for the IDE to discover the `grafana` MCP server.

## 4. Automated Verification Script
Run the included stdio JSON-RPC validator (reads `GRAFANA_SERVICE_ACCOUNT_TOKEN` from `.env`):
```powershell
python scripts/mcp_validate.py
```
