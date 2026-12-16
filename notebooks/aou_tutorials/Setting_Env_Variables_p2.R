# --- AUTO-GENERATED ENVIRONMENT SETUP ---

Sys.setenv(WORKSPACE_CDR = "wb-silky-artichoke-2408.C2025Q4R6")
Sys.setenv(GOOGLE_CLOUD_PROJECT = "<workspace-id>")
Sys.setenv(GOOGLE_PROJECT = "<workspace-id>")
Sys.setenv(WORKSPACE_BUCKET = "gs://<your-bucket>")
Sys.setenv(WORKSPACE_TEMP_BUCKET = "NOT_FOUND")
Sys.setenv(EXPORT_BUCKET = "gs://<your-bucket>")
Sys.setenv(bucket_aou_tutorial = "gs://<tutorial-notebooks-bucket>")
Sys.setenv(bucket_id_aou_tutorial = "aou-tutorial-notebooks")
Sys.setenv(bucket_migrated = "NOT_FOUND")
Sys.setenv(bucket_id_migrated = "NOT_FOUND")

# --- VERIFICATION BLOCK ---

vars_to_check <- c("WORKSPACE_CDR", "GOOGLE_CLOUD_PROJECT", "GOOGLE_PROJECT", "WORKSPACE_BUCKET", "WORKSPACE_TEMP_BUCKET", "EXPORT_BUCKET", "bucket_aou_tutorial", "bucket_id_aou_tutorial", "bucket_migrated", "bucket_id_migrated")

cat("\n🔍 Current Workspace Variables:\n")
for (v in vars_to_check) {
  value <- Sys.getenv(v)
  # Prints the name (padded to 22 chars) and the value
  cat(sprintf("  %-22s : %s\n", v, value))
}
message("\n✅ Environment Loaded Successfully.")
