# Optional private repository activity

The public dashboard continues without credentials. A private count of “not synced” means unknown, not zero.

To enable totals and private push tracking, create a fine-grained personal access token in GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens. Resource owner: your personal account. Repository access: all repositories (or select a subset if you intentionally want partial coverage). Repository permission: Metadata (read-only). Account permission: Events (read-only). No write or contents permission is needed. Set an expiry; rotate it before expiry.

In the profile repository, Settings → Secrets and variables → Actions, create a repository secret named `PRIVATE_ACTIVITY_TOKEN`. Never paste the token into a README, commit, issue or chat. Run the Refresh dynamic GitHub profile workflow. The default workflow token remains separate and handles public API and publishing.

Only counts, activity dates and stable hashes of private event IDs are persisted publicly. Private repo names, IDs, commit SHAs, messages and refs are not written to files. Private activity is included only for owner-owned repositories visible to the token and only for personal PushEvents. GitHub public/private event feeds are delayed and limited; past missing events cannot be guaranteed. Turning off or losing token access does not delete historical activity. A partially scoped token produces a partial private count.

The public activity feed never uses the private token. Recent public repository metadata may appear with a separate “Repo push (metadata)” label when the public event feed lags; this is not a recorded event ID.
