import hashlib
import json
import subprocess
from pathlib import Path

import httpx
import pytest

from aero_vector import fetch_db1b
from aero_vector.fetch_db1b import FetchError, download, fetch, main

REPO = Path(__file__).resolve().parents[1]
PAYLOAD = bytes(range(256)) * 40  # 10240 bytes, larger than the test chunk size
CHUNK = 1024


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_client(body: bytes = PAYLOAD, content_length: int | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"content-length": str(content_length or len(body))}
        return httpx.Response(200, content=body, headers=headers)

    return httpx.Client(transport=httpx.MockTransport(handler))


def write_pins(tmp_path: Path, year: int = 2023, digest: str | None = None) -> Path:
    pins = {
        "year": year,
        "vintage": "2026-01-01",
        "files": [
            {"name": f"f{i}.zip", "url": f"https://example.test/f{i}.zip",
             "sha256": digest or sha(PAYLOAD)}
            for i in range(2)
        ],
    }
    path = tmp_path / "pins.json"
    path.write_text(json.dumps(pins))
    return path


def test_download_reassembles_response_larger_than_chunk(tmp_path):
    seen = []

    def handler(request):
        def gen():
            for i in range(0, len(PAYLOAD), 3000):
                seen.append(i)
                yield PAYLOAD[i : i + 3000]

        return httpx.Response(200, content=gen(), headers={"content-length": str(len(PAYLOAD))})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    dest = tmp_path / "out.zip"
    digest = download(client, "https://example.test/x", dest, sha(PAYLOAD), CHUNK)
    assert len(PAYLOAD) > CHUNK
    assert dest.read_bytes() == PAYLOAD
    assert digest == sha(PAYLOAD)


def test_good_payload_passes(tmp_path):
    out = fetch(2023, write_pins(tmp_path), tmp_path / "raw", make_client(), CHUNK)
    assert [p.read_bytes() for p in out] == [PAYLOAD, PAYLOAD]


def test_fetch_downloads_all_pinned_files(tmp_path):
    out = fetch(2023, write_pins(tmp_path), tmp_path / "raw", make_client(), CHUNK)
    assert sorted(p.name for p in out) == ["f0.zip", "f1.zip"]


def test_checksum_mismatch_fails(tmp_path):
    pins = write_pins(tmp_path, digest="0" * 64)
    with pytest.raises(FetchError, match="SHA-256 mismatch"):
        fetch(2023, pins, tmp_path / "raw", make_client(), CHUNK)
    assert not list((tmp_path / "raw").glob("*"))


def test_truncated_response_fails(tmp_path):
    client = make_client(PAYLOAD[:500], content_length=len(PAYLOAD))
    with pytest.raises(FetchError):
        download(client, "https://example.test/x", tmp_path / "o.zip", sha(PAYLOAD), CHUNK)
    assert not (tmp_path / "o.zip").exists()


def test_year_disagreement_refused(tmp_path):
    with pytest.raises(FetchError, match="year"):
        fetch(2022, write_pins(tmp_path), tmp_path / "raw", make_client(), CHUNK)


def test_unpinned_entries_refused(tmp_path):
    path = write_pins(tmp_path)
    pins = json.loads(path.read_text())
    pins["files"][0]["sha256"] = None
    path.write_text(json.dumps(pins))
    with pytest.raises(FetchError, match="incomplete"):
        fetch(2023, path, tmp_path / "raw", make_client(), CHUNK)


def test_main_exit_code_nonzero(tmp_path, monkeypatch):
    pins = write_pins(tmp_path, digest="0" * 64)
    stub = make_client()
    monkeypatch.setattr(fetch_db1b.httpx, "Client", lambda **kw: stub)
    assert main(["--year", "2023", "--pins", str(pins), "--raw-dir", str(tmp_path / "raw")]) == 1


def test_pin_records_checksums_and_vintage(tmp_path):
    path = write_pins(tmp_path)
    pins = json.loads(path.read_text())
    for f in pins["files"]:
        f["sha256"] = None
    pins["vintage"] = None
    path.write_text(json.dumps(pins))
    result = fetch_db1b.pin(2023, path, tmp_path / "raw", make_client(), CHUNK)
    assert all(f["sha256"] == sha(PAYLOAD) for f in result["files"])
    assert result["vintage"]


def test_committed_pins_record_one_year_with_public_urls():
    pins = fetch_db1b.load_pins(fetch_db1b.DEFAULT_PINS)
    assert isinstance(pins["year"], int)
    assert all(f["url"].startswith("https://transtats.bts.gov/PREZIP/") for f in pins["files"])


def test_raw_dir_is_git_ignored():
    result = subprocess.run(
        ["git", "check-ignore", "data/raw/example.zip"], cwd=REPO, capture_output=True
    )
    assert result.returncode == 0
