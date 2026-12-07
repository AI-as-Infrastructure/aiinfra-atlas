## ADDED Requirements

### Requirement: Self-Hosted Phoenix Server
The system SHALL use a Phoenix server run on the production host from the
application's own virtualenv, at the same pinned `arize-phoenix` version the
backend imports, with its data stored in a dedicated directory on that host.

#### Scenario: Server and client versions match
- **GIVEN** the backend imports `phoenix` from the application virtualenv
- **WHEN** the Phoenix service starts
- **THEN** it SHALL run from the same virtualenv and package version

#### Scenario: Application requires Phoenix
- **GIVEN** the Phoenix service is not running
- **WHEN** the application services start
- **THEN** systemd SHALL start Phoenix first, and SHALL NOT start the
  application if Phoenix fails to start

### Requirement: Phoenix Access Control
The Phoenix server SHALL accept network connections only from the host itself,
SHALL require authentication, and SHALL be reachable from outside the host only
through a Cloudflare tunnel route covered by an Access application for that
exact hostname, whose policy names individual approved people.

#### Scenario: Direct connection refused
- **WHEN** a client outside the host connects to any Phoenix port, HTTP or gRPC
- **THEN** the connection SHALL fail

#### Scenario: Approved person explores data
- **GIVEN** a person named in the Access policy with a Phoenix Viewer account
- **WHEN** they open the Phoenix hostname
- **THEN** they SHALL authenticate to Cloudflare Access and then to Phoenix
- **AND** SHALL be able to read traces and annotations
- **AND** SHALL NOT be able to modify or delete data or create API keys

#### Scenario: Person not in the policy
- **WHEN** anyone not named in the Access policy requests the Phoenix hostname,
  on any path including the REST API
- **THEN** Cloudflare Access SHALL refuse them before the request reaches Phoenix

#### Scenario: Coverage verified
- **WHEN** the operator checks the Phoenix hostname
- **THEN** `https://<hostname>/.well-known/cloudflare-access-protected-resource/`
  SHALL return `200`
- **AND** a `404` SHALL be treated as a misconfiguration to fix before any
  participant data is collected

### Requirement: Single Phoenix Endpoint Setting
`PHOENIX_COLLECTOR_ENDPOINT` SHALL be the only Phoenix location setting, used by
telemetry export, REST calls, the span client, the backup job and every
utility script. No component SHALL default to a hosted Phoenix URL.

#### Scenario: Endpoint unset
- **GIVEN** `PHOENIX_COLLECTOR_ENDPOINT` is not set
- **WHEN** a component that needs Phoenix initialises
- **THEN** it SHALL fail with an error naming the setting
- **AND** SHALL NOT fall back to another URL

#### Scenario: Trace export
- **GIVEN** `PHOENIX_COLLECTOR_ENDPOINT=http://127.0.0.1:6006`
- **WHEN** telemetry initialises
- **THEN** traces SHALL export to `http://127.0.0.1:6006/v1/traces`

### Requirement: Phoenix Data Backup
The Phoenix database SHALL be backed up nightly as a consistent file copy, in
addition to the API export of spans with merged annotations, into the same
dated backup folder.

#### Scenario: Nightly backup
- **WHEN** the nightly backup runs
- **THEN** it SHALL write an online copy of the Phoenix database file
- **AND** SHALL write the parquet export of each project in
  `PHOENIX_PROJECT_BACKUPS`

#### Scenario: Restore
- **GIVEN** the Phoenix data directory is lost
- **WHEN** an operator restores the latest database copy and restarts Phoenix
- **THEN** spans and annotations SHALL be as of that backup

### Requirement: Phoenix API Calls to the Configured Endpoint
All Phoenix REST API calls SHALL use `PHOENIX_COLLECTOR_ENDPOINT` as their base
URL and SHALL authenticate with `Authorization: Bearer {PHOENIX_API_KEY}`.

#### Scenario: Annotation API
- **GIVEN** `PHOENIX_COLLECTOR_ENDPOINT` is configured
- **WHEN** the system queries span annotations
- **THEN** the endpoint SHALL be `{PHOENIX_COLLECTOR_ENDPOINT}/v1/projects/{project}/span_annotations`

#### Scenario: Feedback Submission
- **GIVEN** a user submits feedback
- **WHEN** the annotation is sent to Phoenix
- **THEN** it SHALL be posted to `{PHOENIX_COLLECTOR_ENDPOINT}/v1/span_annotations`
- **AND** SHALL be associated with the correct span

#### Scenario: Project deletion
- **GIVEN** the configured key is a system key
- **WHEN** `make seed-reset` deletes a project
- **THEN** the deletion SHALL succeed through the API

### Requirement: Fail-Closed Phoenix Configuration Errors
The system SHALL fail with an actionable error when Phoenix configuration is
missing or Phoenix is unreachable, rather than degrade silently.

#### Scenario: Missing endpoint
- **GIVEN** `PHOENIX_COLLECTOR_ENDPOINT` is unset
- **WHEN** the application starts
- **THEN** it SHALL log an error naming the setting and the expected local value

#### Scenario: Phoenix unreachable
- **GIVEN** the Phoenix server is down
- **WHEN** inter-rating or feedback needs it
- **THEN** the request SHALL fail closed with an error naming Phoenix
- **AND** answers SHALL still stream, since trace export is asynchronous

## REMOVED Requirements

### Requirement: Phoenix Space Configuration
**Reason**: Phoenix Cloud spaces no longer exist; Phoenix Cloud has closed.
**Migration**: Use `PHOENIX_COLLECTOR_ENDPOINT` pointing at the self-hosted server.

### Requirement: Consistent Space Configuration
**Reason**: No spaces on a self-hosted server.
**Migration**: One endpoint setting, per "Single Phoenix Endpoint Setting".

### Requirement: Phoenix OTEL Trace Export Endpoint
**Reason**: Specified a Phoenix Cloud space URL.
**Migration**: Covered by "Single Phoenix Endpoint Setting".

### Requirement: Phoenix Client Initialization
**Reason**: Specified the backup client's space-based default URL.
**Migration**: The backup client reads `PHOENIX_COLLECTOR_ENDPOINT`.

### Requirement: Zero Data Loss During Migration
**Reason**: Concerned the move between Phoenix Cloud URL formats.
**Migration**: Historical data is archived from backups; see `design.md`, decision 8.

### Requirement: Performance Unchanged
**Reason**: Concerned the move between Phoenix Cloud URL formats.
**Migration**: None.

### Requirement: Phoenix API Calls
**Reason**: Specified Phoenix Cloud space-based URLs.
**Migration**: Replaced by "Phoenix API Calls to the Configured Endpoint".

### Requirement: Clear Error Messages for Configuration Issues
**Reason**: Warned about legacy Phoenix Cloud endpoints, which no longer exist.
**Migration**: Replaced by "Fail-Closed Phoenix Configuration Errors".
