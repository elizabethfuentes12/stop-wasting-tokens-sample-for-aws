#!/usr/bin/env python3
import aws_cdk as cdk

from stack import ContextOverflowAgentStack

app = cdk.App()

ContextOverflowAgentStack(app, "ContextOverflowAgentStack")

app.synth()
