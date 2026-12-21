"""Client acquisition URL support, separate from server extraction."""
from posixpath import splitext
from urllib.parse import unquote, urlsplit

from osbi_contracts.urls import canonical_url as normalize

_ATTACHMENT_SUFFIXES = frozenset({
    '.wp', '.wps', '.wpt', '.pdf', '.ofd', '.doc', '.docx', '.docm', '.dot', '.dotx',
    '.xls', '.xlsx', '.xlsm', '.ppt', '.pptx', '.pptm', '.odt', '.ods', '.odp',
    '.rtf', '.txt', '.csv', '.tsv', '.epub',
    '.zip', '.rar', '.7z', '.tar', '.gz', '.bz2', '.xz',
    '.mp3', '.mp4', '.m4a', '.m4v', '.wav', '.wma', '.wmv', '.avi', '.mov',
    '.mkv', '.webm', '.ogg', '.flac',
    '.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tif', '.tiff', '.svg', '.ico',
    '.exe', '.msi', '.dmg', '.iso', '.apk', '.deb', '.rpm',
})


def attachment_url(url):
    """Recognize file suffixes in the decoded path, excluding query/fragment text."""
    return splitext(unquote(urlsplit(url).path))[1].lower() in _ATTACHMENT_SUFFIXES


def canonical_url(value, *, supported_only=False):
    url = normalize(value)
    if supported_only and attachment_url(url):
        return ""
    return url


def forbidden_url(url, fragments):
    """Reject known attachments and configured domain/path URL substrings."""
    return attachment_url(url) or any(fragment in url for fragment in fragments)
