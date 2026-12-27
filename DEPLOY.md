# Docker and Cloud Run

## Docker

From the repository folder:

```
docker build -t civic-signal backend
docker run --rm --env-file backend/.env -v civic-data:/app/data -p 127.0.0.1:8000:8000 civic-signal
```

`127.0.0.1` keeps it reachable from this computer only. The image holds no key: it is passed in when
the container starts. The `civic-data` volume keeps reports when the container is replaced.

## Cloud Run

**These steps have not been run yet.** They need a Google Cloud project with billing turned on, and
may cost money.

Keep the service **private**. The API has no login, so anyone who could reach it could spend your
Gemini quota and store files, and anyone with a report's ID could read it.

1. Install the [gcloud CLI](https://cloud.google.com/sdk/docs/install), then run `gcloud init`.
2. Turn on the services and store the key. In Secret Manager's web page, create a secret named
   `gemini-api-key` and paste the key there, so it does not stay in your terminal history.

   ```
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
   ```

3. Create an identity that can read only that secret. Replace `PROJECT_ID`:

   ```
   gcloud iam service-accounts create civic-signal
   gcloud secrets add-iam-policy-binding gemini-api-key --member serviceAccount:civic-signal@PROJECT_ID.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor
   ```

4. Deploy in Mumbai:

   ```
   gcloud run deploy civic-signal --source backend --region asia-south1 --no-allow-unauthenticated --service-account civic-signal@PROJECT_ID.iam.gserviceaccount.com --set-secrets GEMINI_API_KEY=gemini-api-key:latest --set-env-vars DEMO_MODE=true,GOOGLE_GENAI_USE_VERTEXAI=FALSE --max-instances 1 --memory 1Gi
   ```

5. Reach it from your computer, signed in as you:

   ```
   gcloud run services proxy civic-signal --region asia-south1 --port 8000
   ```

Delete it when you finish: `gcloud run services delete civic-signal --region asia-south1`.

### Limits

- **Reports disappear when Cloud Run restarts the container.** SQLite and the media files live in the
  container. Real use needs Cloud SQL and Cloud Storage. `--max-instances 1` is there because two
  containers would each have their own separate database.
- The app cannot use a private service directly. It works through the proxy above.
- Before making it public: add login, limits per user and lasting storage.
