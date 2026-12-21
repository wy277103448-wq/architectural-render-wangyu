"""Download one completed RunningHub node and publish verified images locally."""
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile, is_zipfile

from PIL import Image


_HOST = "rh-canvas-files.xiaoyaoyou.com"
_LIMIT = 256 * 1024 * 1024  # Per image, including each decompressed ZIP member.
_EXT = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}


def _digest(path):
    h = sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _copy(src, dst):
    total = 0
    while block := src.read(1024 * 1024):
        total += len(block)
        if total > _LIMIT:
            raise RuntimeError("IMAGE_TOO_LARGE")
        dst.write(block)
    if not total:
        raise RuntimeError("EMPTY_IMAGE")


def _public_path(output):
    url = output.get("url") if isinstance(output, dict) else None
    if (not isinstance(url, str) or type(output.get("code")) is not int or output["code"] != 0
            or not url.isascii() or not url.isprintable() or any(c in url for c in " ?#\\")):
        raise RuntimeError("INVALID_NODE_OUTPUT")
    try:
        parts = urlsplit(url)
    except ValueError:
        raise RuntimeError("INVALID_NODE_OUTPUT") from None
    if (parts.scheme != "https" or parts.netloc not in (_HOST, _HOST + ":443")
            or not parts.path.startswith("/") or parts.path.startswith("//") or parts.path == "/"):
        raise RuntimeError("INVALID_NODE_OUTPUT")
    return parts.path


def _outputs(cli, project, node, count, expected):
    items = cli("node", "outputs", node, "-p", project).get("items")
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise RuntimeError("INVALID_NODE_OUTPUT")
    data = items[0].get("data")
    if (items[0].get("nodeKey") != node or not isinstance(data, dict)
            or data.get("status") != "finished"):
        raise RuntimeError("NODE_NOT_CONFIRMED")
    outputs = data.get("outputs")
    if not isinstance(outputs, list) or len(outputs) != count:
        raise RuntimeError("OUTPUT_COUNT_MISMATCH")
    urls = [o.get("url") for o in outputs]
    if expected is not None and (not all(expected) or urls != expected):
        raise RuntimeError("节点产物与指定任务不一致，未下载其他版本")
    return outputs


def _node_files(cli, project, node, stage, count, expected):
    paths = [_public_path(o) for o in _outputs(cli, project, node, count, expected)]
    files = []
    for i, path in enumerate(paths):
        file = stage / f"source-{i}"
        # Pinned host, default TLS verification, no cookies, credentials or redirects.
        try:
            with closing(HTTPSConnection(_HOST, timeout=90)) as conn:
                conn.request("GET", path)
                with conn.getresponse() as response:
                    if response.status != 200:
                        raise RuntimeError(f"IMAGE_HTTP_{response.status}")
                    with file.open("xb") as dst:
                        _copy(response, dst)
                    if response.length:
                        raise RuntimeError("INCOMPLETE_IMAGE")
        except (OSError, HTTPException, ValueError):
            raise RuntimeError("IMAGE_DOWNLOAD_FAILED") from None
        files.append(file)
    return files


def _cli_files(info, inbox, stage, count):
    files = sorted(inbox.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in files):
        raise RuntimeError("INVALID_DOWNLOAD")
    if len(files) == 1:
        file = files[0]
        if (("path" in info and Path(info["path"]).resolve() != file.resolve())
                or ("bytes" in info and info["bytes"] != file.stat().st_size)
                or ("sha256" in info and str(info["sha256"]).lower() != _digest(file))):
            raise RuntimeError("DOWNLOAD_METADATA_MISMATCH")
        if is_zipfile(file):
            with ZipFile(file) as archive:
                entries = [item for item in archive.infolist() if not item.is_dir()]
                if len(entries) != count:
                    raise RuntimeError("OUTPUT_COUNT_MISMATCH")
                files = []
                for i, entry in enumerate(entries):
                    # Never use names or paths supplied by the archive.
                    target = stage / f"source-{i}"
                    with archive.open(entry) as src, target.open("xb") as dst:
                        _copy(src, dst)
                    files.append(target)
    if len(files) != count:
        raise RuntimeError("OUTPUT_COUNT_MISMATCH")
    return files


def _prepare(src, stem, stage, directory, pending):
    if src.stat().st_size > _LIMIT:
        raise RuntimeError("IMAGE_TOO_LARGE")
    with Image.open(src, formats=list(_EXT)) as im:
        im.verify()
    with Image.open(src, formats=list(_EXT)) as im:
        im.load()
        if getattr(im, "is_animated", False):
            raise RuntimeError("ANIMATED_OUTPUT")
        original = directory / (stem + _EXT[im.format])
        png = directory / (stem + ".png")
        pending[original] = src
        if original != png:
            converted = stage / png.name
            im.save(converted, format="PNG")
            pending[png] = converted
        return {"original": str(original), "png": str(png), "width": im.width,
                "height": im.height, "format": im.format, "sha256": _digest(src)}


def download(cli, project, node, directory, *, expected_count=1, expected_urls=None):
    """Return original-image metadata and paths. An existing result is never replaced."""
    if not project or not node or type(expected_count) is not int or expected_count < 1:
        raise ValueError("INVALID_DOWNLOAD_ARGUMENT")
    if expected_urls is not None:
        _outputs(cli, project, node, expected_count, expected_urls)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp)
        inbox = stage / "cli"
        inbox.mkdir()
        try:
            info = cli("download", "--node", node, "-p", project, "--out", str(inbox))
        except RuntimeError as exc:
            if str(exc) != "MEDIA_SOURCE_DENIED":
                raise
            method = "cli-node-outputs"
            sources = _node_files(cli, project, node, stage, expected_count, expected_urls)
        else:
            method = "cli"
            if expected_urls is not None:
                _outputs(cli, project, node, expected_count, expected_urls)
            try:
                sources = _cli_files(info, inbox, stage, expected_count)
            except BadZipFile:
                raise RuntimeError("INVALID_DOWNLOAD_ZIP") from None

        pending = {}
        try:
            files = [_prepare(src, f"result-{i:02}", stage, directory, pending)
                     for i, src in enumerate(sources, 1)]
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            raise RuntimeError("INVALID_IMAGE") from None
        # An interrupted local write may have left some bytes but no receipt.
        if any(p.exists() and (p.is_symlink() or not p.is_file() or _digest(p) != _digest(src))
               for p, src in pending.items()):
            from uuid import uuid4
            directory = directory / ("recovered-" + uuid4().hex[:10])
            directory.mkdir()
            pending = {directory / p.name: src for p, src in pending.items()}
            for record in files:
                for key in ("original", "png"):
                    record[key] = str(directory / Path(record[key]).name)
        created = []
        try:
            for target, source in pending.items():
                if target.is_file() and not target.is_symlink() and _digest(target) == _digest(source):
                    continue
                with source.open("rb") as src, target.open("xb") as dst:
                    created.append(target)
                    _copy(src, dst)
        except BaseException:
            for target in created:
                target.unlink(missing_ok=True)
            raise
        return {"files": files, "method": method}
