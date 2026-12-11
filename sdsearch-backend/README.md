# SDSearch backend

SDSearch crawls permitted public webpages and serves keyword search from its own MongoDB index. A web app and an Android app can use the same versioned JSON API. A new database returns an empty result set until the crawler indexes its first eligible page.

## Run locally

Use Python 3.12 and MongoDB Community Edition or Atlas. Run the following commands from this directory. Local execution uses the database configured in `.env`. AWS credentials are needed only for SSM secrets, Lambda dispatch, or deployment.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**Linux Bash**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

If the Python 3.12 executable is unavailable and you already use uv, `uv venv --seed --python 3.12 .venv` creates the environment and installs Python 3.12 when needed. Continue with the activation command for your operating system.

1. On Windows, install the MongoDB Community MSI with the Windows service option. Use `Get-Service MongoDB` to check it and `Start-Service MongoDB` from an elevated shell if needed. On Linux, install the official `mongodb-org` package for your distribution and use `sudo systemctl enable --now mongod`. Keep the local server bound to loopback. The example URI connects to port 27017. [MongoDB Community installation](https://www.mongodb.com/docs/manual/administration/install-community/)
2. For Atlas, create a cluster and a database user scoped to `sdsearch`. Grant the initializer permission to create collections and indexes. The worker needs read/write access and database statistics. Add the development machine's public IP to the project's IP access list, then put the Atlas Drivers connection string in `MONGODB_URI`. Percent-encode reserved characters in credentials. Keep TLS and certificate verification enabled. [Atlas connections](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/)
3. Set `ADMIN_API_KEY` in the private `.env` to a randomly generated secret. The public API can run while this is empty. Set `CRAWLER_CONTACT_URL` to your crawler information or contact page. Review each site's terms, content licenses, and crawl policy before importing seeds.
4. Initialize the selected database, import seeds, run a small batch, and start the API.

```bash
python -m scripts.initialize_database
python -m scripts.import_seed_urls
python -m scripts.run_local_crawler --max-pages 4
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

`python -m scripts.run_local_crawler` uses the configured batch size. `python -m app.main` uses `API_HOST`, `API_PORT`, and `DEBUG` for the local launcher. For a first crawl you can narrow `resources/seed_urls.txt` to the Quotes to Scrape practice site. Import is idempotent and registers exact seed hostnames. Removing a line from the seed file affects subsequent imports. Existing domain policies and queue entries persist.

Open [Swagger UI](http://localhost:8000/docs) or [ReDoc](http://localhost:8000/redoc). Use a word from an indexed page to search.

```powershell
Invoke-RestMethod 'http://localhost:8000/api/v1/health'
(Invoke-RestMethod 'http://localhost:8000/api/v1/search?q=world').data
```

```bash
curl -s http://localhost:8000/api/v1/health
curl -sG http://localhost:8000/api/v1/search --data-urlencode 'q=world'
```

## Components

| Location | Responsibility |
| --- | --- |
| `app/routes`, `app/controllers` | Register shared HTTP endpoints, authenticate admin operations, coordinate service calls |
| `app/schemas`, `app/models` | Pydantic request and response contracts, BSON-compatible domain records |
| `app/services`, `app/repositories` | Indexing, ranking, queue administration, analytics and MongoDB access |
| `app/crawler` | Scrapy spider, scheduler, verified transport, robots policies, Trafilatura extraction and storage pipelines |
| `app/database`, `app/config` | Reusable PyMongo client, explicit index initialization, settings, logging and SSM resolution |
| `app/security`, `app/middleware`, `app/exceptions`, `app/utils` | Authentication, URL restrictions, request budgets, error handling and normalization |
| `app/handlers` | Mangum API entry point and bounded crawler Lambda entry point |
| `scripts`, `resources`, `infrastructure` | Local commands, seeds, shared deployment logic, ECR lifecycle rules and SAM template |

The API path is **client → API Gateway HTTP API → Mangum/FastAPI → controller → service → repository → MongoDB**. The Pydantic response models form the MVC view. Synchronous request handlers run blocking PyMongo operations in FastAPI's worker pool. MongoClient is reused across warm API invocations. Index initialization is a separate operator command. [FastAPI documentation](https://fastapi.tiangolo.com/)

The ingestion path is **EventBridge or admin dispatch → crawler Lambda → bounded Scrapy subprocess → MongoDB**. Both Lambda functions use the same image digest. A local administrative start launches the equivalent background worker. Each batch owns a fresh Twisted reactor. The API returns HTTP 202 after dispatch and the administrator can inspect run history.

## Database and crawler

| Collection | Stored information and indexes |
| --- | --- |
| `web_pages` | Cleaned text, original fetch identity, canonical URL, domain, title, headings, keywords, language, timestamps, graph and quality signals, indexability, snippet limit. Unique normalized URL, partial unique searchable content hash, weighted text, canonical, active/domain, freshness and suggestion indexes. |
| `crawl_queue` | Unique normalized URL, original URL, domain, depth, priority, state, retry count, eligibility, lease owner and expiry, completion and error. Indexed for ordered claiming and lease recovery. |
| `domains` | Exact-host policy, cooldown and a bounded sample of inbound referring domains. Separate control records hold the pause flag, worker lease and UTC daily quotas. |
| `crawl_history` | Per-run identifier, start and finish times, termination reason and counts of claims, indexing, duplicates, failures and blocks. |
| `search_logs` | Optional duration, candidate count and timestamp. A TTL index expires records at their stored expiry. |

Timestamps are BSON datetimes. API identifiers are strings, and dates serialize in UTC. The initializer can be rerun against an unchanged schema. Changing the definition of an existing index requires a planned migration.

1. The worker acquires a persistent run lease, recovers expired processing entries, and makes due completed entries eligible again. Atomic `find_one_and_update` claims sort by priority and eligibility. Queue transitions require matching ownership and a valid lease.
2. Before claiming more work, the worker checks the operator pause, deadline, database size, batch size, and UTC daily allowance. The daily allowance counts claimed URL attempts including blocked and failed fetches. Robots lookups and redirects can add HTTP requests. In-flight work can finish after a pause. A killed process leaves recoverable leases.
3. The downloader verifies DNS answers for both address families and connects a socket directly to a validated endpoint. HTTPS uses the original hostname for SNI and certificate verification. The same transport and domain policy apply to redirects, robots files, XML sitemaps and sitemap indexes. Only standard HTTP/HTTPS ports are accepted. Download and inflated-body limits apply before parsing.
4. The crawler reads robots policies, honors crawl delays, and uses bounded concurrency and AutoThrottle. It checks robots again at redirected destinations. A missing robots file (404/410) permits crawling. Permission denials block the URL, and unavailable robots policies defer processing. HTTP 429 and applicable 503 responses persist a host cooldown. Other transient failures use exponential backoff. An exhausted retry allowance leaves a failed entry for review.
5. Allowed HTML hyperlinks and sitemap locations enter the persistent queue within the discovery depth and link limits. Each page contributes a bounded number of URLs. External domains require prior registration or explicitly enabled discovery. To exclude a host, set `allowed: false` on its `domains` record. Operator-added seeds preserve existing exclusions.
6. Scrapy selectors extract metadata and links. Trafilatura extracts main text. Normalization removes repeating lines, boilerplate and extra whitespace. Publication dates and language remain null when unavailable. Same-host canonical hints help group aliases, and a unique SHA-256 hash suppresses duplicate active text. Raw HTML lives only in the worker's memory.
7. Robots meta and X-Robots-Tag control indexing, link following, and snippet length. The extractor excludes `data-nosnippet` sections. Known restricted or removed pages leave the public index. Admin deletion removes searchable text and leaves a URL tombstone to honor removal requests on future crawls. Contact and licensing decisions remain with the operator.

The scheduler polls storage between small groups of requests. It uses the greater of MongoDB logical data size and allocated collection storage, plus index size. Concurrent writes, logs, indexes, other databases and Atlas quota accounting can use additional space. Leave headroom. A storage guard can stop discovery while requests already in flight complete. Inspect the dashboard and Atlas metrics before raising limits. [MongoDB database statistics](https://www.mongodb.com/docs/manual/reference/command/dbstats/) · [Atlas storage limits](https://www.mongodb.com/docs/atlas/reference/faq/storage/) · [Scrapy downloader middleware](https://docs.scrapy.org/en/2.13/topics/downloader-middleware.html)

## Search and ranking

MongoDB retrieves candidates with `$text` and `$meta: "textScore"`. Text index weights are **title 10, keywords 7, headings 5, description 4, content 1**. The native text index uses language `none` to retain terms across languages. Language filters apply to stored metadata. Quoted input supports MongoDB phrase matching. Queries stay inside the local index. [MongoDB text indexes](https://www.mongodb.com/docs/manual/core/indexes/index-types/index-text/)

The service retrieves at most 500 candidates by default plus one overflow marker. It projects ranking metadata first and fetches content only for the requested page. It deduplicates by canonical URL and content hash, reranks consistently, and uses document ID as a tie-breaker. The score is the weighted mean of normalized signals.

| Signal | Default | Calculation |
| --- | ---: | --- |
| Text relevance | 45% | MongoDB text score divided by the highest score in the candidate window |
| Title relevance | 20% | Query-token coverage plus a title phrase-match bonus |
| Content quality | 15% | Bounded text length, vocabulary size, title and heading availability |
| Domain authority | 10% | Saturating count of distinct referring domains observed during discovery |
| Freshness | 10% | Exponential decay from the known publication or modification date |

Weights are starting heuristics. Missing authority and freshness use 0.5. Optional domain diversity penalizes repeated hosts. Freshness ordering uses known publication/modification timestamps and places undated pages last. Date filters use inclusive UTC *publication* dates. Updating the index between requests can change subsequent pages.

`total_results` counts deduplicated matches in the candidate window. `count_scope` reports this explicitly, and `candidate_limit_reached` reports overflow. Native MongoDB text scoring supplies the retrieval signal. Snippets are plain text with a list of matched terms. Render them using text nodes on the web and ordinary text spans on Android. Suggestions use normalized title and keyword prefixes with a multikey index. Popular terms are ranked by document frequency in a bounded sample of indexed pages. Analytics can stay disabled.

## REST API

All paths below are relative to `/api/v1`. Success responses have `success`, `message`, and typed `data`. Errors have `success: false`, a safe message and `error.code`/`error.details`. `X-Request-ID` correlates responses with structured application logs.

| Public method and path | Input or output |
| --- | --- |
| `GET /search` | Required `q`. Optional `page`, `limit`, `sort=relevance\|freshness`, `domain`, `language`, `date_from`, `date_to`. Dates use YYYY-MM-DD. |
| `GET /search/suggestions` | Prefix `q` and optional `limit` |
| `GET /search/popular` | Optional `limit` |
| `GET /webpages/{webpage_id}` | Public metadata and a directive-limited description |
| `GET /statistics` | Indexed and active page counts and discovered host count |
| `GET /health` | MongoDB readiness and database initialization status, HTTP 503 when unavailable |

## Web frontend

The static web app is in `frontend/dist`. Serve that directory over HTTP and configure `web-config.json` with either the same-origin API path (`/api/v1`) or the API's absolute HTTP(S) URL. For local development, start the API as described above, set `apiBase` to `http://localhost:8000/api/v1`, add the frontend origin (for example `http://localhost:4173`) to `CORS_ALLOWED_ORIGINS`, then serve the frontend from the project directory:

```powershell
python -m http.server 4173 --directory frontend/dist
```

The browser app uses only public API endpoints. Saved pages and search preferences are stored in that browser; never put `ADMIN_API_KEY` in frontend configuration or browser code.

Every administrative call requires `X-Admin-Key` over HTTPS in production. Keep the key on an operator-controlled client. Distributing the key in a web build or APK grants its holders administrative access.

| Administrative method and path | Input or output |
| --- | --- |
| `POST /admin/crawler/seeds` | `{"urls":["https://quotes.toscrape.com/"]}` registers hosts and enqueues seeds |
| `POST /admin/crawler/start` | Optional `{"max_pages":2}`. Returns 202 and a run ID. |
| `GET /admin/crawler/status` | Enable/pause/schedule flags, queue counts, last successful crawl, optional retained search count and mean duration |
| `GET /admin/crawler/queue` | Optional `status`, `offset`, `limit`. States are pending, processing, completed, failed and blocked. |
| `GET /admin/crawler/history` | Recent batches with `offset` and `limit` |
| `POST /admin/crawler/retry` | `{"url":"https://quotes.toscrape.com/"}` requeues a failed or blocked URL subject to policy |
| `POST /admin/crawler/recrawl` | Same body, schedules a completed or failed URL for refresh |
| `POST /admin/crawler/pause` and `POST /admin/crawler/resume` | Persist or clear the operator pause flag |
| `DELETE /admin/webpages/{webpage_id}` | Remove the page and suppress future indexing for known URL identities |

Example using an admin key already supplied through the shell environment.

```powershell
$headers = @{'X-Admin-Key' = $env:ADMIN_API_KEY}
Invoke-RestMethod -Method Post -Headers $headers -Uri 'http://localhost:8000/api/v1/admin/crawler/start' -ContentType 'application/json' -Body '{"max_pages":2}'
```

```bash
curl -sS -X POST http://localhost:8000/api/v1/admin/crawler/start \
  -H "X-Admin-Key: $ADMIN_API_KEY" -H 'Content-Type: application/json' -d '{"max_pages":2}'
```

## Configuration and security

`.env.example` lists local settings and starting values. Copy it to `.env` for local use and keep that file private. Use process environment variables for service installations. The API has explicit input lengths, candidate windows, request-body and time budgets. PyMongo has pool, selection, connection and operation deadlines. JSON logs omit search text, raw URL queries, request bodies, secrets and webpage content. Search analytics store timing and counts only. TTL cleanup happens asynchronously.

| Settings | Purpose |
| --- | --- |
| `APP_*`, `API_*`, `DEBUG`, `CORS_ALLOWED_ORIGINS`, `MAX_REQUEST_BYTES` | API metadata, version prefix, launcher, timeout and allowed origins. Set the exact deployed browser and Capacitor origins. |
| `MONGODB_*`, `ADMIN_API_KEY`, `SSM_*_PARAMETER` | MongoDB connection, limits and authentication. SSM parameters take precedence over local secret values. |
| `CRAWLER_ENABLED`, `CRAWLER_AUTO_SCHEDULE`, `CRAWLER_FUNCTION_NAME` | Master gate, schedule status and asynchronous AWS dispatch. EventBridge scheduling is controlled by SAM. |
| `CRAWLER_*` crawl limits, agent and contact | Default depth 3, 25 URLs per batch, 250 per UTC day, concurrency 4 globally and 1 per host, 2-second delay, 20-second request timeout, 3 retries, 168-hour refresh interval. |
| `CRAWLER_RUN_SECONDS`, `CRAWLER_LEASE_SECONDS` | Default 270-second child budget and 420-second lease. Lease must outlast the configured worker budget by at least ten seconds. Lambda also applies its actual remaining time. |
| `MAX_RESPONSE_SIZE_BYTES`, `*_INDEXED_CONTENT_LENGTH`, `MAX_INDEXED_PAGES`, `MAX_DATABASE_STORAGE_MB` | Starting bounds of 2 MiB per response, 200–50,000 cleaned characters, 5,000 indexed pages and 350 MiB of database usage. |
| `SEARCH_*`, `SUGGESTION_MAX_LIMIT`, `RANKING_*` | Search limit 10 by default, maximum 50, 256-character query, 500 candidates, 15 suggestions. Adjust ranking weights and optional diversity. |
| `ENABLE_SEARCH_LOGGING`, `SEARCH_LOG_RETENTION_DAYS`, `LOG_LEVEL` | Optional analytics, seven-day starting retention and application logging. Analytics counts cover retained records. |
| `AWS_REGION`, `AWS_ECR_REPOSITORY`, `SDSEARCH_STACK` | Deployment wrapper environment or CLI options. Wrappers read the shell environment. |
| `RUNTIME_SETTINGS_JSON` | Optional JSON object of nonsecret application settings, supplied in SAM through `RuntimeSettings`. Keys match the settings above and override individual environment values. Secret names, region, worker target and schedule status have dedicated sources. Respect Lambda's total environment size limit. |

## Deploy to AWS

Deployment is explicit. Infrastructure comprises two x86-64 Lambda functions, one HTTP API, a disabled EventBridge rule, scoped execution roles and log groups. Default API memory/timeout/concurrency are 512 MB / 20 s / 2. Crawler defaults are 1,024 MB / 300 s / 1. The HTTP API starts at three requests per second with a burst of six, and CloudWatch retains logs for seven days. Account-level limits also apply. [AWS SAM](https://docs.aws.amazon.com/serverless-application-model/) · [Lambda container requirements](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)

**Budget and network preparation**

1. In AWS Billing and Cost Management, open **Budgets → Create budget → Cost budget**. Choose a monthly amount you can afford, configure actual and forecast thresholds, add your email, and confirm subscriptions where applicable. Configure alerts before exposing the API or enabling scheduling. Alerts can arrive after charges accrue and do not enforce a hard spending cap. Lambda, ECR storage, API Gateway, EventBridge, CloudWatch, Parameter Store options, data transfer and network services can incur charges. Check account eligibility and regional pricing. [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)
2. Use a remotely reachable MongoDB deployment. A developer's loopback address inside Lambda points back to Lambda. Standard non-VPC Lambda egress has no guaranteed fixed IP for Atlas allowlisting. For controlled static egress, design a VPC with a managed egress path and Elastic IP or use an eligible Atlas private connectivity option. NAT gateways, endpoints, transfer and eligible Atlas tiers can carry ongoing charges. For a student budget, local crawling and local API use avoid that trade-off. The template provisions no VPC or network access-list entries. Avoid broad Atlas network access. [Atlas IP access lists](https://www.mongodb.com/docs/atlas/security/ip-access-list/) · [Lambda VPC internet access](https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc-internet.html)
3. From an authorized workstation, initialize and seed the *target* Atlas database using the local commands above. In Systems Manager Parameter Store create Standard **SecureString** parameters `/sdsearch/mongodb-uri` and `/sdsearch/admin-key` in the deployment region. Enter secrets through the console or your secret-management workflow. The crawler role can read only the MongoDB parameter. The API role also reads the admin key. Supply `ParameterKeyArn` and an appropriate KMS key policy for a customer-managed encryption key. Admin-key lookups refresh within five minutes. Recycle warm API environments when rotating the MongoDB URI.
4. Install AWS CLI v2, AWS SAM CLI, Docker with Buildx and the Python requirements. Authenticate the CLI and SDK to the same account and region. The deployment identity needs CloudFormation/SAM, resource creation, IAM role passing and ECR push/repository-policy permissions. The runtime roles in the template have narrower permissions. Verify the account with `aws sts get-caller-identity`.

**Build or deploy**

The Dockerfile pins the official Lambda Python 3.12 base by digest. When adopting an AWS base-image update, update that digest, rebuild for Linux amd64 and verify both handlers. To build a local Linux image, run the following from the project directory.

```bash
docker buildx build --platform linux/amd64 --provenance=false --load -t sdsearch-backend:local .
```

Use one of the deployment commands when ready to create AWS resources.

```powershell
.\scripts\deploy_aws.ps1 --region ap-south-1 --repository sdsearch-backend --stack sdsearch
```

```bash
bash scripts/deploy_aws.sh --region ap-south-1 --repository sdsearch-backend --stack sdsearch
```

The wrappers check prerequisites, discover the account through STS, create or reuse a dedicated tagged private ECR repository, log Docker in over stdin, push a uniquely versioned image, resolve its digest, and deploy the SAM stack. The API URL is printed on success. `Application=SDSearch` identifies resources managed by these scripts. Use a separate repository for unrelated images. The default image handler is `app.handlers.api_lambda_handler.handler`. The crawler overrides it with `app.handlers.crawler_lambda_handler.handler`. [Amazon ECR](https://docs.aws.amazon.com/AmazonECR/latest/userguide/)

To deploy an existing digest directly, use the following command with the actual ECR URI in `IMAGE_URI`. Supply stack parameters again when changing deployment settings. An optional SAM configuration example is in `infrastructure/samconfig.toml.example`.

```bash
sam validate --lint --template-file infrastructure/template.yaml --region ap-south-1
sam deploy --template-file infrastructure/template.yaml --stack-name sdsearch \
  --region ap-south-1 --image-repository "${IMAGE_URI%@*}" --capabilities CAPABILITY_IAM --tags Application=SDSearch \
  --parameter-overrides "ImageUri=$IMAGE_URI" ScheduleEnabled=false
```

**Scheduling and operation**

Use the admin start endpoint or manually invoke the worker with the AWS CLI. A scheduled event and an admin dispatch each run one bounded batch. The event ID prevents replaying a completed logical run. Overlapping workers yield to the MongoDB run lease. Queue ownership and lease recovery preserve pending work across abrupt termination.

```bash
aws lambda invoke --region ap-south-1 --function-name sdsearch-crawler \
  --cli-binary-format raw-in-base64-out --payload '{"max_pages":2}' response.json
```

Enable scheduling by passing `--parameter ScheduleEnabled=true` to a deployment wrapper. The default expression is `rate(1 hour)`. To adjust it, also pass `--parameter 'ScheduleExpression=rate(6 hours)'`. Set `ScheduleEnabled=false` to disable future triggers. The admin pause flag stops new claims during both manual and scheduled work. Use `RuntimeSettings` for nonsecret crawler limits, contact, and storage settings. Set `AllowedOrigins` to a JSON array containing your web origin and the origin actually used by the Android client.

Use a direct SAM deployment with the current image digest to change infrastructure configuration without building a new image. The stack outputs include the API URL, both function names and both log groups. Refer to the handler logs by request or run ID. The API health endpoint reports initialization and connectivity. Administrative crawl history records the reason each batch stopped.

**Image retention and cleanup**

Every deployment gets its own immutable version identifier and uses a digest. ECR lifecycle rules expire untagged images older than seven days and explicitly retired images older than thirty days, measured from image push time. Current tagged releases are retained by default. In a dedicated same-account repository, `--retire-previous` optionally checks image references on every regional Lambda function and published version before marking the replaced digest for expiry. Use this option only when the repository has no external consumers, concurrent rollouts, or rollback requirement for that release. Keep desired rollback digests tagged and outside retirement. [ECR lifecycle rules](https://docs.aws.amazon.com/AmazonECR/latest/userguide/lifecycle_policy_parameters.html)

```powershell
.\scripts\destroy_aws.ps1 --stack sdsearch --region ap-south-1
```

```bash
bash scripts/destroy_aws.sh --stack sdsearch --region ap-south-1
```

Cleanup checks ownership and asks you to type the stack name before deleting the named stack, its API, schedule, functions, roles and log groups. The separate ECR repository, SSM parameters, billing alerts and external MongoDB database survive stack deletion. Review retained images and their storage charges in ECR and remove them separately if no deployment needs them.

## Troubleshooting

| Symptom | What to inspect |
| --- | --- |
| Health returns 503 | Check the MongoDB service, URI, Atlas IP access, TLS, credentials and initialization. Run the initializer with the same database and URI as the API. |
| Search succeeds with zero results | Check protected queue/history and active page count. Confirm that a page was indexed, match words from its content, and check domain/language/date filters. |
| Crawler finishes without indexing | Inspect its run reason, pause flag, storage and daily bounds, URL eligibility times, exact-host policy, robots decisions, content size and duplicate count. |
| Processing entries remain after interruption | Allow the lease to expire. On the next invocation the worker recovers the entries. Inspect failed URLs before retrying. |
| Admin endpoint returns 401 or 503 | Check the exact header, configured secret and SSM read/decrypt access. A missing admin key disables administration. |
| Atlas statistics or writes fail | Check database roles, actual Atlas quota and indexes. The worker stops when it cannot measure storage. Verify headroom before resuming. |
| Deployment reports a concurrency quota or image error | Check the regional Lambda reserved-concurrency allowance, repository access, image digest and Linux amd64 architecture. Review stack events and make a deliberate parameter or quota change. |
| Index initialization reports a conflict | Compare the existing index definitions and language settings with `app/database/index_manager.py`. Back up data before planning an index migration. |

## Scaling path

Retrieval, reranking, extraction and serialization have separate interfaces. A larger deployment can replace the retrieval repository with MongoDB Search, Meilisearch or OpenSearch, introduce BM25 or hybrid vector retrieval, or add bounded response caching. The crawl graph can support PageRank, and new ingestion pipelines can import Common Crawl, news or images. Distributed scheduling would require per-host coordination and shared capacity reservations before increasing worker concurrency. Multilingual analyzers, semantic answers, evidence retrieval and MCP integrations can build on the same page IDs and API contracts.
