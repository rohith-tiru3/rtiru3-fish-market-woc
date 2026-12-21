# Module 8: Infrastructure as Code and CI/CD

**Optional** · about 3 hours · after module 7

## Why this matters

If your platform only exists because you clicked through a portal, nobody can rebuild it, review it or tear it down safely. Defining it as code, and deploying your pipeline through automated checks, is what turns a demo into something a client could run.

## You will learn to

- describe storage, compute and permissions as code
- manage Terraform state safely
- run checks on every pull request and deploy on merge
- destroy everything cleanly when you're done

## Tasks

1. **Pick your tool.** Terraform or OpenTofu (any platform), Azure Bicep, or AWS CDK. Write decision record.
2. **Codify the platform.** Recreate what you built by hand in earlier modules: storage for the three layers, your compute or warehouse, the identity your pipeline runs as with least-privilege access, and the budget alert from module 1.
   - Local platform: use the Terraform Docker provider to create your MinIO and PostgreSQL containers, or Docker Compose plus a short decision record explaining why.
3. **State.** Store Terraform state remotely (a storage account or S3 bucket with locking). Local platform: local state is fine, but keep it out of Git.
4. **Parameterise.** Variables for name prefix, region and environment, so a second copy (`dev` and `demo`) is one command.
5. **CI on pull requests** (GitHub Actions or Azure DevOps), in your own repository: store credentials as repository secrets (**Settings** > **Secrets and variables** > **Actions**), never in the Solirius organisation:
   - pre-commit checks (see module 2)
   - unit tests in `tests/`
   - `terraform fmt -check` and `terraform validate`, plus `terraform plan` posted to the PR if you can
   - your transformations against the `--clean` dataset, with data tests
6. **CD on merge.** Deploy your pipeline code (DAGs, dbt project, jobs) automatically when a PR merges.
7. **Tear down.** Prove that `terraform destroy` (or equivalent) removes everything, then bring it back with `apply`.

## Done when

- [ ] Creating the platform from scratch is one command
- [ ] State is stored safely and not in Git
- [ ] CI runs on every PR and blocks merging when checks fail
- [ ] Merging deploys the pipeline without manual steps
- [ ] Destroy and recreate demonstrated
- [ ] No secrets in code; CI uses repository or pipeline secrets, or OIDC federation

## Stretch

- Use OIDC federation from GitHub Actions to Azure or AWS instead of long-lived keys.
- Add a cost estimate to each PR (for example, Infracost).

## Submit in Google Classroom

Link to a PR showing CI results, and the output of a destroy followed by an apply.

## Resources

- Terraform tutorials: <https://developer.hashicorp.com/terraform/tutorials> · OpenTofu: <https://opentofu.org/docs/>
- Terraform Docker provider: <https://registry.terraform.io/providers/kreuzwerker/docker/latest/docs>
- Azure Bicep: <https://learn.microsoft.com/azure/azure-resource-manager/bicep/overview>
- AWS CDK: <https://docs.aws.amazon.com/cdk/v2/guide/home.html>
- GitHub Actions: <https://docs.github.com/actions> · OIDC: <https://docs.github.com/actions/security-for-github-actions/security-hardening-your-deployments/about-security-hardening-with-openid-connect>
