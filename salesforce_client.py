"""A minimal Salesforce Files client. Credentials live only for one request."""
import io
import re

from docx import Document
from pypdf import PdfReader
import requests


def text_for(name, body):
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(body)).pages[:8])
    if ext == "docx":
        return "\n".join(p.text for p in Document(io.BytesIO(body)).paragraphs)
    if ext in {"txt", "md", "csv", "json", "rst", "log"}:
        return body.decode("utf-8", errors="replace")
    return ""


def build_sosl(query):
    # A small term allowlist keeps the search expression separate from user input.
    terms = [w for w in re.findall(r"[\w]+", query, flags=re.UNICODE) if 2 <= len(w) <= 70]
    ignored = {"the", "and", "or", "to", "not", "for", "is", "of", "me", "about", "any", "search", "find"}
    terms = [w for w in terms if w.lower() not in ignored][:12]
    if not terms:
        raise ValueError("Supply a searchable term")
    return ("FIND {" + " OR ".join('"' + w + '"' for w in terms) +
            "} IN ALL FIELDS RETURNING ContentVersion("
            "Id, Title, FileExtension, ContentDocumentId WHERE IsLatest = true LIMIT 25)")


class SalesforceClient:
    def __init__(self, domain: str, api_version: str | None = None):
        host = domain.strip().lower().removeprefix("https://").rstrip("/")
        if not re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)*[.]my[.]salesforce[.]com", host):
            raise ValueError("Expected a Salesforce My Domain host")
        self.domain = host
        self.instance_url = f"https://{host}"
        self.api_version = api_version or "v62.0"
        if not re.fullmatch(r"v[0-9]+[.][0-9]+", self.api_version):
            raise ValueError("Invalid API version")

    def _get(self, token, path, **kwargs):
        response = requests.get(
            f"{self.instance_url}/services/data/{self.api_version}/{path}",
            headers={"Authorization": f"Bearer {token}"}, timeout=(5, 30),
            allow_redirects=False, **kwargs,
        )
        if not 200 <= response.status_code < 300:
            response.close()
            raise RuntimeError(f"File request failed with HTTP {response.status_code}")
        return response

    def download_version_text(self, access_token: str, version_id: str, name: str) -> str:
        if not re.fullmatch(r"[a-zA-Z0-9]{15}(?:[a-zA-Z0-9]{3})?", version_id):
            raise ValueError("Invalid content version id")
        body = bytearray()
        with self._get(access_token, f"sobjects/ContentVersion/{version_id}/VersionData", stream=True) as data:
            for chunk in data.iter_content(65536):
                if len(body) + len(chunk) > 5 * 1024 * 1024:
                    return ""
                body.extend(chunk)
        return text_for(name, bytes(body))

    def search_files(self, access_token: str, query: str) -> list:
        with self._get(access_token, "search", params={"q": build_sosl(query)}) as response:
            records = response.json().get("searchRecords", [])
        results = []
        for pos, row in enumerate(records[:25]):
            title = row.get("Title") or "Untitled"
            suffix = row.get("FileExtension") or ""
            if suffix and not title.lower().endswith("." + suffix.lower()):
                title += "." + suffix
            doc_id = row.get("ContentDocumentId") or ""
            link = self.instance_url
            if re.fullmatch(r"[a-zA-Z0-9]{15}(?:[a-zA-Z0-9]{3})?", doc_id):
                link += f"/lightning/r/ContentDocument/{doc_id}/view"
            snippet = ""
            if pos < 5 and row.get("Id"):
                try:
                    body = self.download_version_text(access_token, row["Id"], title)
                    offsets = [body.lower().find(word) for word in query.lower().split() if len(word) > 3]
                    start = max(0, min((v for v in offsets if v >= 0), default=0) - 240)
                    snippet = body[start:start + 1500]
                except Exception:
                    # Keep the title and URL if an optional preview cannot be extracted.
                    pass
            results.append({"name": title, "url": link, "snippet": snippet})
        return results
