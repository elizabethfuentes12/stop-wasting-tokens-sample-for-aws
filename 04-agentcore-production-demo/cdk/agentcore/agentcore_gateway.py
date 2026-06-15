"""AgentCore Gateway with Lambda tool targets."""

import json
from pathlib import Path

from constructs import Construct

import aws_cdk as cdk
import aws_cdk.aws_bedrockagentcore as agentcore
import aws_cdk.aws_iam as iam
import aws_cdk.aws_lambda as _lambda


class AgentCoreGateway(Construct):
    """Creates an AgentCore Gateway with MCP protocol and Lambda tool targets."""

    def __init__(
        self,
        scope: Construct,
        id: str,
        *,
        role_arn: str,
        flights_table_name: str,
        flights_table_arn: str,
        hotels_table_name: str,
        hotels_table_arn: str,
        bookings_table_name: str,
        bookings_table_arn: str,
        async_jobs_table_name: str,
        async_jobs_table_arn: str,
    ) -> None:
        super().__init__(scope, id)

        self.gateway = agentcore.CfnGateway(
            self,
            "Gateway",
            name="TravelAgentGateway",
            description="MCP Gateway for travel planning tools with semantic routing",
            protocol_type="MCP",
            protocol_configuration=agentcore.CfnGateway.GatewayProtocolConfigurationProperty(
                mcp=agentcore.CfnGateway.MCPGatewayConfigurationProperty(
                    instructions=(
                        "Travel planning tools: search flights, search hotels, "
                        "compare prices (async), book flights, book hotels, get booking details."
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
                    "dynamodb:UpdateItem",
                    "dynamodb:Scan",
                    "dynamodb:Query",
                ],
                resources=[
                    flights_table_arn,
                    hotels_table_arn,
                    bookings_table_arn,
                    async_jobs_table_arn,
                ],
            )
        )

        env = {
            "FLIGHTS_TABLE": flights_table_name,
            "HOTELS_TABLE": hotels_table_name,
            "BOOKINGS_TABLE": bookings_table_name,
            "ASYNC_JOBS_TABLE": async_jobs_table_name,
        }

        # Create the async worker Lambda first (start_price_comparison needs its ARN)
        worker_fn = _lambda.Function(
            self,
            "Tool-price_comparison_worker",
            function_name="travel-agent-price-comparison-worker",
            runtime=_lambda.Runtime.PYTHON_3_11,
            handler="lambda_function.handler",
            code=_lambda.Code.from_asset("../lambda_tools/price_comparison_worker"),
            environment=env,
            role=lambda_role,
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
        )

        for schema in schemas:
            tool_name = schema["name"]

            tool_env = dict(env)
            if tool_name == "start_price_comparison":
                tool_env["PRICE_WORKER_FUNCTION_ARN"] = worker_fn.function_arn

            fn = _lambda.Function(
                self,
                f"Tool-{tool_name}",
                function_name=f"travel-agent-{tool_name}",
                runtime=_lambda.Runtime.PYTHON_3_11,
                handler="lambda_function.handler",
                code=_lambda.Code.from_asset(f"../lambda_tools/{tool_name}"),
                environment=tool_env,
                role=lambda_role,
                timeout=cdk.Duration.seconds(30),
                memory_size=256,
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

        # Grant start_price_comparison permission to invoke the worker
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                actions=["lambda:InvokeFunction"],
                resources=[worker_fn.function_arn],
            )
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
