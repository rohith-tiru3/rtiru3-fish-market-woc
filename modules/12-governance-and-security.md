# Module 12: Governance and Security

**Optional** · about 2.5 hours · after module 6

## Why this matters

The spreadsheet put every customer's name, email, phone and home address in front of anyone who opened it. The data here is synthetic, but treat it as real: most of our clients are in the public sector, where getting this wrong makes the news. Good governance lets analysts do their job without seeing personal data they don't need.

## You will learn to

- find and classify personal data
- pseudonymise or mask it in the layers that don't need it
- grant access by role, following least privilege
- make data discoverable with a catalogue: descriptions, owners and classifications

## Tasks

1. **Classify.** List every column in every layer and label it, for example: `public`, `internal`, `personal`, `personal (contact)`. Which columns identify a person directly? Which do so in combination?
2. **Minimise and pseudonymise.**
   - Silver: keep personal data only where a use case needs it. Replace it with a stable `customer_id` where you can.
   - Gold: no direct identifiers. If an analyst needs to count distinct customers, a key is enough. If postcodes are needed, consider keeping only the district (for example `N19`).
   - Hash with a secret salt or use a lookup table; explain why plain hashing of an email is not enough.
3. **Roles.** Define at least two roles: `engineer` (bronze to gold) and `analyst` (gold only). Implement them on your platform and prove the analyst cannot read emails. Local platform: DuckDB has no users or grants, so load gold into PostgreSQL for this task.
4. **Secrets.** Move every credential the pipeline uses into Key Vault, Secrets Manager or, locally, environment variables loaded from an untracked file.
5. **Catalogue.** Register the gold tables with a description, an owner and a classification for each column: Microsoft Purview, AWS Glue Data Catalog with Lake Formation, Unity Catalog, or locally OpenMetadata, DataHub or dbt docs with column `meta`.
6. **Retention.** Propose how long raw personal data should be kept in bronze and how it would be deleted on request. Write it as a decision record.

## Done when

- [ ] Every column classified
- [ ] No direct identifiers in gold
- [ ] An analyst role exists and is shown to be unable to read personal data
- [ ] No credentials in code or config files in Git
- [ ] Gold tables catalogued with descriptions, owners and classifications
- [ ] Retention and deletion approach written

## Stretch

- Implement column-level masking (for example, Unity Catalog column masks or Lake Formation column permissions) instead of separate tables.
- Write a short data protection impact assessment outline for the platform.

## Submit in Google Classroom

Your classification table, and evidence that the analyst role cannot see emails.

## Resources

- ICO guide to UK GDPR (data minimisation, pseudonymisation): <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/>
- Microsoft Purview: <https://learn.microsoft.com/purview/> · Unity Catalog: <https://docs.databricks.com/data-governance/unity-catalog/index.html>
- AWS Lake Formation: <https://docs.aws.amazon.com/lake-formation/latest/dg/what-is-lake-formation.html>
- OpenMetadata: <https://docs.open-metadata.org/> · DataHub: <https://datahubproject.io/docs/>
