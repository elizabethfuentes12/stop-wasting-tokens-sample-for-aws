"""Shared configuration for local and production environments.

Table names and region are resolved from environment variables.
In production, CDK injects these into the AgentCore Runtime.
Locally, they default to the same names CDK creates.
"""

import os

import boto3

STACK_NAME = "ContextOverflowAgentStack"

SESSION_STORE_TABLE = os.environ.get("SESSION_STORE_TABLE", f"{STACK_NAME}-SessionStore")


def get_dynamodb_resource():
    """Get DynamoDB resource using default credential chain."""
    session = boto3.Session()
    return session.resource("dynamodb")
