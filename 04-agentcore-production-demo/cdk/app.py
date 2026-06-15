#!/usr/bin/env python3
import aws_cdk as cdk

from stack import TokenEfficientTravelAgentStack

app = cdk.App()

TokenEfficientTravelAgentStack(app, "TokenEfficientTravelAgentStack")

app.synth()
