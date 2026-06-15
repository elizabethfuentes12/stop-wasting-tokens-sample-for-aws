"""Shared configuration for local and production environments.

Table names and region are resolved from environment variables.
In production, CDK injects these into the AgentCore Runtime.
Locally, they default to the same names CDK creates.
"""

import os

import boto3

STACK_NAME = "TokenEfficientTravelAgentStack"

FLIGHTS_TABLE = os.environ.get("FLIGHTS_TABLE", f"{STACK_NAME}-Flights")
HOTELS_TABLE = os.environ.get("HOTELS_TABLE", f"{STACK_NAME}-Hotels")
BOOKINGS_TABLE = os.environ.get("BOOKINGS_TABLE", f"{STACK_NAME}-Bookings")
ASYNC_JOBS_TABLE = os.environ.get("ASYNC_JOBS_TABLE", f"{STACK_NAME}-AsyncJobs")


def get_dynamodb_resource():
    """Get DynamoDB resource using default credential chain."""
    session = boto3.Session()
    return session.resource("dynamodb")
