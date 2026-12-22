# Decision 001
- Date: 2026-12-21
- Options: AWS, Azure, Localhost(Mac)
- Decision: AWS
- Why:
  - Learn a few relevant AWS modules
  - Learn about Serverless Computing
  - Be able to use pipelines provided by AWS
- Consequences:
  - A slightly longer learning curve beyond scope of this training
  - Challenge not to hit the upper billing limit of 30$

# Decision 002
- Date: 2026-12-22
- Options: src/ layout from the main README, or the layout your tools expect (a dbt project, a Dagster project, a Databricks asset
bundle).
- Decision: src/ layout from the main README.
- Why:
  - Simple hierarchy
  - Scripts, Source code and tests are segregated.
  - Layout seems easily deployable in docker/AWS/Azure virtual containers.
  - Simple and easy to work locally.
- Consequences:
  - Might involve quite a few relative references in source code and test files.
