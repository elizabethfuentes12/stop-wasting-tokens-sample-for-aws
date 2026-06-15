"""Main CDK stack: DynamoDB SessionStore + Secrets Manager + AgentCore Gateway + Runtime."""

import aws_cdk as cdk
import aws_cdk.aws_dynamodb as dynamodb
import aws_cdk.aws_secretsmanager as secretsmanager
from constructs import Construct

from agentcore import AgentCoreGateway, AgentCoreRole, AgentCoreRuntime


class ContextOverflowAgentStack(cdk.Stack):
    def __init__(self, scope: Construct, id: str, **kwargs) -> None:
        super().__init__(scope, id, **kwargs)

        # --- DynamoDB SessionStore ---
        # Stores large tool outputs (logs, datasets) keyed by session_id + pointer.
        # Enables the Memory Pointer Pattern: tools store data here and return only
        # a short pointer key to the LLM — keeping large payloads out of context.

        session_store = dynamodb.Table(
            self,
            "SessionStoreTable",
            table_name=f"{id}-SessionStore",
            partition_key=dynamodb.Attribute(
                name="session_id", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="pointer", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",  # Automatic cleanup after 1 hour
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        # --- Secrets Manager ---

        openai_key_secret = secretsmanager.Secret(
            self,
            "OpenAIKeySecret",
            secret_name=f"/{id}/openai-api-key",
            description="OpenAI API key for the log analysis agent",
        )

        # --- AgentCore IAM role ---

        execution_role = AgentCoreRole(self, "AgentCoreRole")
        session_store.grant_read_data(execution_role.role)
        openai_key_secret.grant_read(execution_role.role)

        # --- AgentCore Gateway (MCP semantic tool routing) ---

        gateway = AgentCoreGateway(
            self,
            "AgentCoreGateway",
            role_arn=execution_role.role.role_arn,
            session_store_table_name=session_store.table_name,
            session_store_table_arn=session_store.table_arn,
        )

        # --- AgentCore Runtime (connects to Gateway via MCP) ---

        runtime = AgentCoreRuntime(
            self,
            "AgentCoreRuntime",
            role_arn=execution_role.role.role_arn,
            environment_variables={
                "AWS_REGION": self.region,
                "SESSION_STORE_TABLE": session_store.table_name,
                "OPENAI_KEY_SECRET_ARN": openai_key_secret.secret_arn,
                "GATEWAY_URL": gateway.gateway.attr_gateway_url,
            },
        )

        # --- Outputs ---

        cdk.CfnOutput(self, "SessionStoreTableName", value=session_store.table_name)
        cdk.CfnOutput(self, "OpenAIKeySecretArn", value=openai_key_secret.secret_arn)
        cdk.CfnOutput(self, "GatewayUrl", value=gateway.gateway.attr_gateway_url)
        cdk.CfnOutput(self, "AgentRuntimeArn", value=runtime.runtime.attr_agent_runtime_arn)
        cdk.CfnOutput(self, "GatewayId", value=gateway.gateway.attr_gateway_identifier)
