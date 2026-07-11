"""Shared AWS infrastructure.

Credentials-injectable, consumer-agnostic boto3 wrappers and typed errors.
Used by both ``apps.s3_ingest`` (default credential chain) and
``apps.audible_s3`` (explicit provider creds). No DB access, no HTTP
knowledge — pure infrastructure.
"""
