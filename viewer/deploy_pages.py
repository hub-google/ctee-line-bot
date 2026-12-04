"""Deploy the artifact returned by upload-pages-artifact, without listing artifacts."""
import json
import os
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


def request_json(url, token, payload=None):
    req = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + token,
                           "Accept": "application/vnd.github+json",
                           "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=20) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"GitHub API HTTP {exc.code}; request ID "
                           f"{exc.headers.get('x-github-request-id', 'unknown')}") from None


def deploy(request=request_json, sleep=time.sleep):
    artifact_id = int(os.environ["PAGES_ARTIFACT_ID"])
    if artifact_id <= 0:
        raise ValueError("Pages artifact ID must be positive")
    base = f"{os.environ['GITHUB_API_URL']}/repos/{os.environ['GITHUB_REPOSITORY']}/pages/deployments"
    oidc = request(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"],
                   os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])["value"]
    token = os.environ["GH_TOKEN"]
    print(f"Deploying uploaded Pages artifact ID {artifact_id}", flush=True)
    deployment = request(base, token, {
        "artifact_id": artifact_id, "pages_build_version": os.environ["GITHUB_SHA"],
        "environment": "github-pages", "oidc_token": oidc,
    })
    deploy_id = quote(str(deployment["id"]), safe="")
    page_url = deployment["page_url"]
    parsed = urlsplit(page_url)
    if parsed.scheme != "https" or not parsed.hostname or any(c.isspace() for c in page_url):
        raise RuntimeError("Invalid Pages URL returned by GitHub")
    print(f"Pages deployment ID {deploy_id}", flush=True)
    terminal_failures = {"deployment_failed", "deployment_content_failed",
                         "deployment_cancelled", "deployment_lost"}
    last_status = None
    for attempt in range(36):
        status = request(f"{base}/{deploy_id}", token)["status"]
        if status != last_status:
            print(f"Pages status: {status}", flush=True)
            last_status = status
        if status == "succeed":
            return page_url
        if status in terminal_failures:
            raise RuntimeError(f"Pages deployment ended: {status}")
        if attempt < 35:
            sleep(5)
    raise RuntimeError(f"Pages deployment still {last_status}; see deployment ID {deploy_id}")


if __name__ == "__main__":
    url = deploy()
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"page_url={url}", file=output)
