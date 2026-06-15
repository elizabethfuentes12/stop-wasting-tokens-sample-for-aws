"""Main CDK stack: DynamoDB + Secrets Manager + AgentCore Gateway + Runtime."""

import aws_cdk as cdk
import aws_cdk.aws_dynamodb as dynamodb
import aws_cdk.aws_secretsmanager as secretsmanager
from constructs import Construct

from agentcore import AgentCoreGateway, AgentCoreRole, AgentCoreRuntime


class TokenEfficientTravelAgentStack(cdk.Stack):
    def __init__(self, scope: Construct, id: str, **kwargs) -> None:
        super().__init__(scope, id, **kwargs)

        # --- DynamoDB tables ---

        flights_table = dynamodb.Table(
            self,
            "FlightsTable",
            table_name=f"{id}-Flights",
            partition_key=dynamodb.Attribute(
                name="flight_id", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        hotels_table = dynamodb.Table(
            self,
            "HotelsTable",
            table_name=f"{id}-Hotels",
            partition_key=dynamodb.Attribute(
                name="hotel_id", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        bookings_table = dynamodb.Table(
            self,
            "BookingsTable",
            table_name=f"{id}-Bookings",
            partition_key=dynamodb.Attribute(
                name="booking_id", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        async_jobs_table = dynamodb.Table(
            self,
            "AsyncJobsTable",
            table_name=f"{id}-AsyncJobs",
            partition_key=dynamodb.Attribute(
                name="job_id", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # --- Secrets Manager ---

        openai_key_secret = secretsmanager.Secret(
            self,
            "OpenAIKeySecret",
            secret_name=f"/{id}/openai-api-key",
            description="OpenAI API key for the travel agent",
        )

        # --- AgentCore IAM role ---

        execution_role = AgentCoreRole(self, "AgentCoreRole")

        openai_key_secret.grant_read(execution_role.role)

        # --- AgentCore Gateway (MCP semantic tool routing) ---

        gateway = AgentCoreGateway(
            self,
            "AgentCoreGateway",
            role_arn=execution_role.role.role_arn,
            flights_table_name=flights_table.table_name,
            flights_table_arn=flights_table.table_arn,
            hotels_table_name=hotels_table.table_name,
            hotels_table_arn=hotels_table.table_arn,
            bookings_table_name=bookings_table.table_name,
            bookings_table_arn=bookings_table.table_arn,
            async_jobs_table_name=async_jobs_table.table_name,
            async_jobs_table_arn=async_jobs_table.table_arn,
        )

        # --- AgentCore Runtime (connects to Gateway via MCP) ---

        runtime = AgentCoreRuntime(
            self,
            "AgentCoreRuntime",
            role_arn=execution_role.role.role_arn,
            environment_variables={
                "AWS_REGION": self.region,
                "OPENAI_KEY_SECRET_ARN": openai_key_secret.secret_arn,
                "GATEWAY_URL": gateway.gateway.attr_gateway_url,
            },
        )

        # --- Outputs ---

        cdk.CfnOutput(self, "FlightsTableName", value=flights_table.table_name)
        cdk.CfnOutput(self, "HotelsTableName", value=hotels_table.table_name)
        cdk.CfnOutput(self, "BookingsTableName", value=bookings_table.table_name)
        cdk.CfnOutput(self, "AsyncJobsTableName", value=async_jobs_table.table_name)
        cdk.CfnOutput(self, "OpenAIKeySecretArn", value=openai_key_secret.secret_arn)
        cdk.CfnOutput(self, "GatewayUrl", value=gateway.gateway.attr_gateway_url)
        cdk.CfnOutput(self, "AgentRuntimeArn", value=runtime.runtime.attr_agent_runtime_arn)
        cdk.CfnOutput(self, "GatewayId", value=gateway.gateway.attr_gateway_identifier)
