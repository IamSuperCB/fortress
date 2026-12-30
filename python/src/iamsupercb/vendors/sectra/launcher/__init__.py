"""Sectra URL launch (shared-secret flavour): seal and open launch URLs for Uniview.

A launch URL opens a patient or accession in the PACS for a user. Its query is the plain
parameters, encrypted with AES-256-GCM and signed with HMAC-SHA256 using two keys derived
(HKDF) from one shared secret, in the wire format of the Sectra .NET reference SDK.
"""

from iamsupercb.vendors.sectra.launcher.errors import ExpiredError, LauncherError, UnsealError
from iamsupercb.vendors.sectra.launcher.request import LaunchRequest
from iamsupercb.vendors.sectra.launcher.shared_secret import QUERY_NAME, Unsealed, secure, unseal
from iamsupercb.vendors.sectra.launcher.url import (
    build_launch_url,
    make_request,
    open_launch_query,
)
from iamsupercb.vendors.sectra.launcher.validate import Check, Report, validate_launch_query

__all__ = [
    "QUERY_NAME",
    "Check",
    "ExpiredError",
    "LaunchRequest",
    "LauncherError",
    "Report",
    "UnsealError",
    "Unsealed",
    "build_launch_url",
    "make_request",
    "open_launch_query",
    "secure",
    "unseal",
    "validate_launch_query",
]
