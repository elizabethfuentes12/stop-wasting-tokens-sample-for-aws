"""AgentCore Gateway with Lambda tool targets — Memory Pointer Pattern."""

import json
from pathlib import Path

from constructs import Construct

import aws_cdk as cdk
import aws_cdk.aws_bedrockagentcore as agentcore
import aws_cdk.aws_iam as iam
import aws_cdk.aws_lambda as _lambda


class AgentCoreGateway(Construct):
    """Creates an AgentCore Gateway with MCP protocol and Lambda tool targets.

    Each Lambda tool reads/writes from DynamoDB SessionStore using session_id + pointer.
    The Gateway handles semantic routing — the agent discovers tools via MCP.
    """

    def __init__(
        self,
        scope: Construct,
        id: str,
        *,
        role_arn: str,
        session_store_table_name: str,
        session_store_table_arn: str,
    ) -> None:
        super().__init__(scope, id)

        self.gateway = agentcore.CfnGateway(
            self,
            "Gateway",
            name="LogAnalysisGateway",
            description="MCP Gateway for log analysis tools — Memory Pointer Pattern with DynamoDB SessionStore",
            protocol_type="MCP",
            protocol_configuration=agentcore.CfnGateway.GatewayProtocolConfigurationProperty(
                mcp=agentcore.CfnGateway.MCPGatewayConfigurationProperty(
                    instructions=(
                        "Log analysis tools that use the Memory Pointer Pattern. "
                        "fetch_application_logs stores data in DynamoDB and returns a pointer. "
                        "All other tools read from DynamoDB using that pointer — "
                        "raw log data never enters the LLM context."
                    ),
                    search_type="SEMANTIC",
                    supported_versions=["2025-03-26"],
                ),
            ),
            authorizer_type="NONE",
            role_arn=role_arn,
        )

        schemas = self._load_tool_schemas()

        lambda_role = iam.Role(
            self,
            "ToolLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSLambdaBasicExecutionRole"
                ),
            ],
        )

        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "dynamodb:GetItem",
                    "dynamodb:PutItem",
                    "dynamodb:DeleteItem",
                ],
                resources=[session_store_table_arn],
            )
        )

        env = {"SESSION_STORE_TABLE": session_store_table_name}

        for schema in schemas:
            tool_name = schema["name"]

            fn = _lambda.Function(
                self,
                f"Tool-{tool_name}",
                function_name=f"log-analysis-{tool_name.replace('_', '-')}",
                runtime=_lambda.Runtime.PYTHON_3_11,
                handler="lambda_function.handler",
                code=_lambda.Code.from_asset(f"../lambda_tools/{tool_name}"),
                environment=env,
                role=lambda_role,
                timeout=cdk.Duration.seconds(30),
                memory_size=512,
            )

            tool_definition = agentcore.CfnGatewayTarget.ToolDefinitionProperty(
                name=schema["name"],
                description=schema["description"],
                input_schema=self._build_schema_definition(schema["input_schema"]),
            )

            target_name = tool_name.replace("_", "-")

            agentcore.CfnGatewayTarget(
                self,
                f"Target-{tool_name}",
                name=target_name,
                gateway_identifier=self.gateway.attr_gateway_identifier,
                credential_provider_configurations=[
                    agentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                        credential_provider_type="GATEWAY_IAM_ROLE",
                    ),
                ],
                target_configuration=agentcore.CfnGatewayTarget.TargetConfigurationProperty(
                    mcp=agentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                        lambda_=agentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                            lambda_arn=fn.function_arn,
                            tool_schema=agentcore.CfnGatewayTarget.ToolSchemaProperty(
                                inline_payload=[tool_definition],
                            ),
                        ),
                    ),
                ),
            )

    def _load_tool_schemas(self) -> list[dict]:
        schema_path = Path(__file__).parent.parent.parent / "tool_schemas" / "tools.json"
        with open(schema_path, encoding="utf-8") as f:
            return json.load(f)

    def _build_schema_definition(
        self, schema: dict
    ) -> agentcore.CfnGatewayTarget.SchemaDefinitionProperty:
        props = {}
        if "properties" in schema:
            props = {
                k: agentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                    type=v.get("type", "string"),
                    description=v.get("description", ""),
                )
                for k, v in schema["properties"].items()
            }

        return agentcore.CfnGatewayTarget.SchemaDefinitionProperty(
            type=schema.get("type", "object"),
            properties=props if props else None,
            required=schema.get("required"),
        )
