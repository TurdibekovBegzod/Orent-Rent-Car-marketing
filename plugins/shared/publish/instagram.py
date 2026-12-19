"""Publishing to the team's own Instagram account through the Facebook page (Content Publishing API, the same System
User token as the ads: instagram_content_publish, pages_manage_posts, pages_read_engagement).

Meta takes a picture only from a public link, a video also as an upload:
  - picture → uploaded to the Facebook page as a hidden (unpublished, temporary) photo with the page's own token; its
    fbcdn link goes to Instagram, and the hidden photo is deleted after publishing — no web server or domain needed;
  - video → a resumable upload of the file straight to Meta (rupload.facebook.com).
Then a container per item → Meta processes it (status FINISHED) → media_publish. Containers that are never published
expire by themselves within 24 h. The token never appears in a result or an error."""

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from ..ads import api

IMAGE = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
VIDEO = {".mp4": "video/mp4", ".mov": "video/quicktime"}
WAIT_IMAGE, WAIT_VIDEO = 120, 900          # seconds Meta may take to process a container


def _call(method: str, path: str, token: str, params: dict | None = None, files: dict | None = None,
          headers: dict | None = None, body: bytes | None = None) -> dict:
    s = api.settings()
    data = {k: (json.dumps(v) if isinstance(v, (dict, list, bool)) else str(v))
            for k, v in (params or {}).items() if v is not None}
    if body is None:
        data["access_token"] = token
        if s["secret"]:
            data["appsecret_proof"] = hmac.new(s["secret"].encode(), token.encode(), hashlib.sha256).hexdigest()
    url = path if path.startswith("https://") else f"https://graph.facebook.com/{s['version']}/{path}"
    hdrs = dict(headers or {})
    if body is not None:                                  # a raw upload (rupload): the token goes in a header
        request = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    elif files:
        boundary = uuid.uuid4().hex
        parts = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                         for k, v in data.items())
        for k, (name, blob, ctype) in files.items():
            parts += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                      f"Content-Type: {ctype}\r\n\r\n").encode() + blob + b"\r\n"
        parts += f"--{boundary}--\r\n".encode()
        hdrs["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        request = urllib.request.Request(url, data=parts, method=method, headers=hdrs)
    elif method == "GET":
        request = urllib.request.Request(f"{url}?{urllib.parse.urlencode(data)}", method="GET")
    else:
        request = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method=method)
    try:
        with urllib.request.urlopen(request, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read().decode("utf-8", "replace")).get("error") or {}
        except ValueError:
            err = {}
        parts = [err.get("message") or f"HTTP {exc.code}", err.get("error_user_title"), err.get("error_user_msg")]
        message = " — ".join(p for p in parts if p).replace(token, "<token>")
        raise api.ApiError(exc.code, err.get("code"), message, err.get("error_subcode")) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise api.ApiError(0, None, f"network error: {getattr(exc, 'reason', exc)}") from None


class Publisher:
    """One publication: the account, the page token, and the hidden photos to delete afterwards."""

    def __init__(self):
        s = api.require("token", "page")
        self.token, self.page = s["token"], s["page"]
        self.ig = s["ig"] or api.instagram_account(self.page)["id"]
        self._page_token = None
        self.hidden = []

    def quota(self) -> dict:
        row = (_call("GET", f"{self.ig}/content_publishing_limit", self.token,
                     {"fields": "config,quota_usage"}).get("data") or [{}])[0]
        return {"used": row.get("quota_usage", 0), "total": (row.get("config") or {}).get("quota_total", 100)}

    def page_token(self) -> str:
        if not self._page_token:
            self._page_token = _call("GET", self.page, self.token, {"fields": "access_token"}).get("access_token")
            if not self._page_token:
                raise api.ApiError(403, 200, "the system user has no access token for the Facebook page — assign "
                                             "the page to the system user with full control (Business Settings)")
        return self._page_token

    def image_url(self, path: str) -> str:
        """A hidden page photo of the picture → its public fbcdn link (the largest size)."""
        p = Path(path)
        pt = self.page_token()
        photo = _call("POST", f"{self.page}/photos", pt, {"published": "false", "temporary": "true"},
                      files={"source": (p.name, p.read_bytes(), IMAGE[p.suffix.lower()])})["id"]
        self.hidden.append(photo)
        images = _call("GET", photo, pt, {"fields": "images"}).get("images") or []
        if not images:
            raise api.ApiError(500, None, "Meta gave no link for the uploaded picture")
        return max(images, key=lambda i: i.get("width", 0))["source"]

    def cleanup(self) -> None:
        for photo in self.hidden:
            try:
                _call("DELETE", photo, self.page_token())
            except api.ApiError:
                pass
        self.hidden = []

    def _video(self, path: str, params: dict) -> str:
        p = Path(path)
        made = _call("POST", f"{self.ig}/media", self.token, dict(params, upload_type="resumable"))
        blob = p.read_bytes()
        _call("POST", made["uri"], self.token, body=blob,
              headers={"Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(blob))})
        return made["id"]

    def _image(self, path: str, params: dict) -> str:
        return _call("POST", f"{self.ig}/media", self.token, dict(params, image_url=self.image_url(path)))["id"]

    def item(self, path: str, params: dict) -> str:
        """A container for one file (video → upload, picture → hidden page photo link)."""
        if Path(path).suffix.lower() in VIDEO:
            return self._video(path, dict(params, media_type=params.get("media_type") or "VIDEO"))
        return self._image(path, params)

    def wait(self, container: str, video: bool) -> None:
        deadline = time.time() + (WAIT_VIDEO if video else WAIT_IMAGE)
        while True:
            st = _call("GET", container, self.token, {"fields": "status_code,status"})
            code = st.get("status_code")
            if code in ("FINISHED", "PUBLISHED"):
                return
            if code in ("ERROR", "EXPIRED"):
                raise api.ApiError(400, None, f"Meta could not process the file: {st.get('status') or code}")
            if time.time() > deadline:
                raise api.ApiError(408, None, "Meta is still processing the file — try again later")
            time.sleep(5 if video else 2)

    def publish(self, container: str) -> dict:
        media = _call("POST", f"{self.ig}/media_publish", self.token, {"creation_id": container})["id"]
        try:
            info = _call("GET", media, self.token, {"fields": "permalink,timestamp"})
        except api.ApiError:
            info = {}
        return {"media_id": media, "permalink": info.get("permalink")}


def run(p: dict) -> dict:
    """Publish a prepared post's payload now; returns {media_id, permalink}."""
    pub = Publisher()
    files, kind, caption = [f["path"] for f in p["files"]], p["kind"], p.get("caption") or None
    try:
        if kind == "reel":
            params = {"media_type": "REELS", "caption": caption, "share_to_feed": p.get("share_to_feed", True)}
            if p.get("cover"):
                params["cover_url"] = pub.image_url(p["cover"]["path"])
            container = pub.item(files[0], params)
            pub.wait(container, True)
        elif kind == "story":
            container = pub.item(files[0], {"media_type": "STORIES"})
            pub.wait(container, files[0].lower().endswith(tuple(VIDEO)))
        elif kind == "carousel":
            children = []
            for f in files:
                child = pub.item(f, {"is_carousel_item": True})
                pub.wait(child, f.lower().endswith(tuple(VIDEO)))
                children.append(child)
            container = _call("POST", f"{pub.ig}/media", pub.token,
                              {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})["id"]
            pub.wait(container, False)
        else:
            container = pub.item(files[0], {"caption": caption})
            pub.wait(container, False)
        return pub.publish(container)
    finally:
        pub.cleanup()
