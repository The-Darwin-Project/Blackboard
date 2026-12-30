{{/*
helm/templates/_helpers.tpl
Centralized label helpers. Single source of truth for all K8s object labels.
Prevents label drift between selectors (Deployment, NetworkPolicy, PDB) and
metadata (ConfigMaps, Secrets, Services).
*/}}

{{/*
Common metadata labels for brain core resources.
Used on: Deployment, Service, ConfigMaps, Secrets, PVC, Route, Ingress, SA, RBAC.
*/}}
{{- define "darwin.labels" -}}
app: darwin-brain
app.kubernetes.io/name: darwin-brain
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Pod selector labels (subset of darwin.labels).
Used on: Deployment.spec.selector, Service.spec.selector, PDB.spec.selector,
         NetworkPolicy.spec.ingress.from.podSelector.
MUST match the pod template labels exactly.
*/}}
{{- define "darwin.selectorLabels" -}}
app: darwin-brain
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Ephemeral agent component labels.
Used on: EventListener, TaskRuns, ephemeral RBAC.
NOTE: app label MUST differ from darwin.selectorLabels to avoid
      EventListener pods polluting the Brain Service endpoints.
*/}}
{{- define "darwin.ephemeralLabels" -}}
app: darwin-ephemeral-dispatcher
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: ephemeral-agent
{{- end }}

{{/*
Qdrant component labels.
*/}}
{{- define "darwin.qdrantLabels" -}}
app.kubernetes.io/name: darwin-qdrant
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: qdrant
{{- end }}

{{/*
Qdrant pod selector labels (subset of the qdrant-deployment.yaml pod template labels).
NOTE: darwin.qdrantLabels carries app.kubernetes.io/name which the pod template does NOT
render, so it must never be used as a selector. Used on: NetworkPolicy.spec.podSelector.
*/}}
{{- define "darwin.qdrantSelectorLabels" -}}
app: darwin-qdrant
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
darwin-archivist worker metadata labels (VMER-2983).
app label MUST differ from darwin.selectorLabels so the worker never joins Brain Service endpoints.
*/}}
{{- define "darwin.archivistLabels" -}}
app: darwin-archivist
app.kubernetes.io/name: darwin-archivist
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: archivist-worker
{{- end }}

{{/*
darwin-archivist pod selector labels.
Used on: Deployment.spec.selector, NetworkPolicy.spec.ingress.from.podSelector (redis/postgres/qdrant).
*/}}
{{- define "darwin.archivistSelectorLabels" -}}
app: darwin-archivist
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
D8 tenancy env for non-Brain workers (darwin-archivist). DEX_ENABLED is decoupled from route.host
(boolean only, no issuer URL). TRUSTED_PROXY_SECRET is deliberately withheld; only the enabled flag is exposed.
Usage: {{ include "darwin.tenancyEnv" . | nindent 12 }}
*/}}
{{- define "darwin.tenancyEnv" -}}
{{- $iam := .Values.iam | default dict -}}
{{- $ttMode := (($iam.taskTokenMode | default "audit") | toString | trim | lower) -}}
{{- if not (has $ttMode (list "off" "audit" "enforce")) -}}
{{- fail (printf "iam.taskTokenMode must be one of off, audit, enforce (got %q)" $ttMode) -}}
{{- end -}}
- name: IAM_ENABLED
  value: {{ $iam.enabled | default false | quote }}
- name: IAM_ENFORCE_ONBOARDING
  value: {{ $iam.enforceOnboarding | default false | quote }}
- name: DARWIN_TASK_TOKEN_MODE
  value: {{ $ttMode | quote }}
- name: DEX_ENABLED
  value: {{ (.Values.dex | default dict).enabled | default false | quote }}
- name: TRUSTED_PROXY_ENABLED
  value: {{ ne ((.Values.trustedProxy | default dict).existingSecret | default "") "" | quote }}
{{- end }}

{{/*
Strict boolean true check: returns "true" only for boolean true or trimmed case-insensitive "true".
Prevents --set-string flag=false from evaluating truthy in Go templates.
*/}}
{{- define "darwin.isTrue" -}}
{{- if eq (toString . | trim | lower) "true" -}}true{{- end -}}
{{- end -}}

{{/*
Cold-archive PostgreSQL env (darwin_events DB on the shared PG16) for Brain (read-only) and darwin-archivist (read-write).
When archive.roles.enabled=false (Stage 1), both use legacy owner 'darwin' + darwin.postgresSecretName.
*/}}
{{- define "darwin.archivePgEnvFor" -}}
{{- $root := .root -}}
{{- $pg := $root.Values.postgres | default dict -}}
{{- $pgHost := trim (toString ($pg.host | default "")) -}}
{{- $pgOn := eq (include "darwin.isTrue" $pg.enabled) "true" -}}
{{- $kgOn := eq (include "darwin.isTrue" ($root.Values.knowledgeGraph | default dict).enabled) "true" -}}
{{- if or $pgOn $kgOn (ne $pgHost "") -}}
{{- $archive := $root.Values.archive | default dict -}}
{{- $rolesRaw := get $archive "roles" -}}
{{- if and (not (kindIs "invalid" $rolesRaw)) (not (kindIs "map" $rolesRaw)) -}}
{{- fail "archive.roles must be a mapping" -}}
{{- end -}}
{{- $roles := $rolesRaw | default dict -}}
{{- $user := "darwin" -}}
{{- $secret := include "darwin.postgresSecretName" $root -}}
{{- if eq (include "darwin.isTrue" $roles.enabled) "true" -}}
{{- if eq .role "rw" -}}
{{- $user = trim (toString (($roles.rw | default dict).user | default "")) -}}
{{- $secret = include "darwin.archiveRwSecretName" $root -}}
{{- else -}}
{{- $user = trim (toString (($roles.ro | default dict).user | default "")) -}}
{{- $secret = include "darwin.archiveRoSecretName" $root -}}
{{- end -}}
{{- end -}}
- name: ARCHIVE_PG_HOST
  value: {{ $pgHost | default (printf "%s-kg-postgres" $root.Release.Name) | quote }}
- name: ARCHIVE_PG_PORT
  value: "5432"
- name: ARCHIVE_PG_DB
  value: {{ $archive.database | default "darwin_events" | quote }}
- name: ARCHIVE_PG_USER
  value: {{ $user | quote }}
- name: ARCHIVE_PG_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ $secret }}
      key: password
{{- end -}}
{{- end }}

{{- define "darwin.archivePgEnvRo" -}}
{{- include "darwin.archivePgEnvFor" (dict "root" . "role" "ro") -}}
{{- end }}

{{- define "darwin.archivePgEnvRw" -}}
{{- include "darwin.archivePgEnvFor" (dict "root" . "role" "rw") -}}
{{- end }}

{{/*
Knowledge Graph PostgreSQL env for darwin-archivist.
Stage 1 (archive.roles.enabled=false): legacy KG_POSTGRES_PASSWORD < KG_POSTGRES_URL (owner 'darwin').
Stage 2 (archive.roles.enabled=true): discrete KG_POSTGRES_{HOST,PORT,DB,USER,PASSWORD} only (no URL, no owner secret).
*/}}
{{- define "darwin.archivistKgPgEnv" -}}
{{- $kg := .Values.knowledgeGraph | default dict -}}
{{- if eq (include "darwin.isTrue" $kg.enabled) "true" -}}
{{- $pg := .Values.postgres | default dict -}}
{{- $archive := .Values.archive | default dict -}}
{{- $rolesRaw := get $archive "roles" -}}
{{- if and (not (kindIs "invalid" $rolesRaw)) (not (kindIs "map" $rolesRaw)) -}}
{{- fail "archive.roles must be a mapping" -}}
{{- end -}}
{{- $roles := $rolesRaw | default dict -}}
{{- $db := $kg.database | default "knowledge_graph" -}}
{{- $host := (trim (toString ($pg.host | default ""))) | default (printf "%s-kg-postgres" .Release.Name) -}}
{{- if eq (include "darwin.isTrue" $roles.enabled) "true" -}}
- name: KG_POSTGRES_HOST
  value: {{ $host | quote }}
- name: KG_POSTGRES_PORT
  value: "5432"
- name: KG_POSTGRES_DB
  value: {{ $db | quote }}
- name: KG_POSTGRES_USER
  value: {{ trim (toString (($roles.kgRw | default dict).user | default "")) | quote }}
- name: KG_POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "darwin.kgRwSecretName" . }}
      key: password
{{- else -}}
- name: KG_POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "darwin.postgresSecretName" . }}
      key: password
- name: KG_POSTGRES_URL
  value: {{ $kg.url | default (printf "postgresql://darwin:$(KG_POSTGRES_PASSWORD)@%s:5432/%s" $host $db) | quote }}
{{- end -}}
{{- end -}}
{{- end }}

{{/*
Dex component labels.
*/}}
{{- define "darwin.dexLabels" -}}
app.kubernetes.io/name: {{ .Release.Name }}
app.kubernetes.io/component: dex
{{- end }}

{{/*
Observer RBAC labels.
*/}}
{{- define "darwin.observerLabels" -}}
app: darwin-brain
app.kubernetes.io/name: darwin-blackboard
app.kubernetes.io/component: observer
{{- end }}

{{/*
Kargo observer RBAC labels.
*/}}
{{- define "darwin.kargoLabels" -}}
app: darwin-brain
app.kubernetes.io/name: darwin-blackboard
app.kubernetes.io/component: kargo-observer
{{- end }}

{{/*
Slack access gate RBAC labels.
*/}}
{{- define "darwin.slackGateLabels" -}}
app: darwin-brain
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: slack-access-gate
{{- end }}

{{/*
Redis standalone component labels.
Used on: Deployment, Service, NetworkPolicy, PDB.
*/}}
{{- define "darwin.redisLabels" -}}
app: darwin-redis
app.kubernetes.io/name: darwin-redis
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: state-store
{{- end }}

{{/*
Redis pod selector labels.
Used on: Deployment.spec.selector, Service.spec.selector, PDB.spec.selector,
         NetworkPolicy.spec.podSelector.
*/}}
{{- define "darwin.redisSelectorLabels" -}}
app: darwin-redis
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Skills Catalog URL env block — reused across the Brain container (deployment.yaml)
and both Tekton TriggerTemplates (tekton-eventlistener.yaml: single-agent and squad).
Strips surrounding whitespace and trailing slash(es) and omits the env var when the
normalized URL is empty or scheme-only (independent of .Values.jenkinsObserver.enabled).
*/}}
{{- define "darwin.skillsCatalogEnv" -}}
{{- if and .Values.jenkinsObserver .Values.jenkinsObserver.skillsCatalog -}}
{{- $url := regexReplaceAll "/+$" (.Values.jenkinsObserver.skillsCatalog.url | default "" | toString | trim) "" -}}
{{- if and $url (not (regexMatch "^[a-zA-Z][a-zA-Z0-9+.-]*:$" $url)) -}}
- name: SKILLS_CATALOG_URL
  value: {{ $url | quote }}
{{- end }}
{{- end }}
{{- end }}


{{/*
Validate every CLI selector in the chart. The sidecar entrypoint / Brain only support 'claude' and 'agy'
(legacy 'gemini' was sunset in VMER-2030); a stale override such as cliType=gemini would otherwise render
fine and crash-loop the sidecar or ephemeral agent at startup. Checked values:
  - sidecars.{architect,sysadmin,developer,qe}.cliType   (enabled sidecars only; empty => 'claude')
  - ephemeralAgents.cli                                  (when ephemeralAgents.enabled; empty tolerated)
  - ephemeralAgents.roleCli.<role>                       (every entry; empty => unset/default)
Usage: {{ include "darwin.validateSidecars" . }}
*/}}
{{- define "darwin.validateSidecars" -}}
{{- $allowed := list "claude" "agy" -}}
{{- range $role := list "architect" "sysadmin" "developer" "qe" -}}
{{- $sc := index $.Values.sidecars $role | default dict -}}
{{- if and (kindIs "map" $sc) (ne (toString (get $sc "enabled")) "false") -}}
{{- $cli := (get $sc "cliType") | default "claude" -}}
{{- if not (has $cli $allowed) -}}
{{- fail (printf "sidecars.%s.cliType=%q is invalid: must be one of %s (legacy 'gemini' was removed in VMER-2030; update or remove the stale override)" $role $cli (join ", " $allowed)) -}}
{{- end -}}
{{- $model := (get $sc "modelName") | default "" -}}
{{- if and (eq $cli "agy") (hasPrefix "claude" $model) -}}
{{- fail (printf "sidecars.%s.cliType is 'agy' but modelName=%q is a Claude model: agy requires a Gemini model (e.g. gemini-4-argon)" $role $model) -}}
{{- end -}}
{{- if and (eq $cli "claude") (hasPrefix "gemini" $model) -}}
{{- fail (printf "sidecars.%s.cliType is 'claude' but modelName=%q is a Gemini model: claude requires a Claude model (e.g. claude-sonnet-5-6)" $role $model) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- $ea := $.Values.ephemeralAgents | default dict -}}
{{- if and (kindIs "map" $ea) (ne (toString (get $ea "enabled")) "false") -}}
{{- $cli := (get $ea "cli") | default "" -}}
{{- if and $cli (not (has $cli $allowed)) -}}
{{- fail (printf "ephemeralAgents.cli=%q is invalid: must be one of %s (legacy 'gemini' was removed in VMER-2030)" $cli (join ", " $allowed)) -}}
{{- end -}}
{{- range $role, $rcli := (get $ea "roleCli" | default dict) -}}
{{- if and $rcli (not (has (toString $rcli) $allowed)) -}}
{{- fail (printf "ephemeralAgents.roleCli.%s=%q is invalid: must be one of %s (legacy 'gemini' was removed in VMER-2030)" $role $rcli (join ", " $allowed)) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end }}

{{/*
Per-sidecar storage env: DEFAULT_WORK_DIR must match the container's actual volume mount (the storage recycler measures
and sweeps that mount), plus the optional sidecars.storageRecycler tunables. Unset tunables are omitted so the
sidecar's validated defaults apply.
Usage: {{ include "darwin.storageEnv" (dict "root" $ "mount" "/data/gitops-developer") | nindent 12 }}
*/}}
{{- define "darwin.storageEnv" -}}
- name: DEFAULT_WORK_DIR
  value: {{ .mount | quote }}
{{- $sr := (.root.Values.sidecars.storageRecycler | default dict) }}
{{- range $env, $key := dict "STORAGE_HIGH_WATERMARK" "highWatermark" "STORAGE_CRITICAL_WATERMARK" "criticalWatermark" "STORAGE_STALE_MS" "staleMs" "STORAGE_SWEEP_INTERVAL_MS" "sweepIntervalMs" }}
{{- $val := get $sr $key }}
{{- if not (kindIs "invalid" $val) }}
{{- if ne (toString $val) "" }}
- name: {{ $env }}
  value: {{ $val | toString | quote }}
{{- end }}
{{- end }}
{{- end }}
{{- end -}}

{{/*
Shared PostgreSQL Secret name containing 'password' key.
Precedence: postgres.existingSecret -> knowledgeGraph.secretName -> {release}-kg-postgres.
*/}}
{{- define "darwin.postgresSecretName" -}}
{{- $pgExt := trim (toString ((.Values.postgres | default dict).existingSecret | default "")) -}}
{{- $kgExt := trim (toString ((.Values.knowledgeGraph | default dict).secretName | default "")) -}}
{{- $pgExt | default ($kgExt | default (printf "%s-kg-postgres" .Release.Name)) -}}
{{- end -}}

{{/*
Least-privilege PostgreSQL role Secret names (VMER-3022).
*/}}
{{- define "darwin.archiveRwSecretName" -}}
{{- $r := (((.Values.archive | default dict).roles | default dict).rw | default dict) -}}
{{- (trim (toString ($r.existingSecret | default ""))) | default (printf "%s-archive-rw" .Release.Name) -}}
{{- end -}}

{{- define "darwin.archiveRoSecretName" -}}
{{- $r := (((.Values.archive | default dict).roles | default dict).ro | default dict) -}}
{{- (trim (toString ($r.existingSecret | default ""))) | default (printf "%s-archive-ro" .Release.Name) -}}
{{- end -}}

{{- define "darwin.kgRwSecretName" -}}
{{- $r := (((.Values.archive | default dict).roles | default dict).kgRw | default dict) -}}
{{- (trim (toString ($r.existingSecret | default ""))) | default (printf "%s-kg-rw" .Release.Name) -}}
{{- end -}}

{{/*
Fail-closed validation for archive.roles (VMER-3022, D-1/D-3/D-5). No-op when archive.roles.enabled=false.
Usage: {{ include "darwin.validateArchiveRoles" . }}
*/}}
{{- define "darwin.validateArchiveRoles" -}}
{{- $archive := .Values.archive | default dict -}}
{{- $rolesRaw := get $archive "roles" -}}
{{- if and (not (kindIs "invalid" $rolesRaw)) (not (kindIs "map" $rolesRaw)) -}}
{{- fail "archive.roles must be a mapping" -}}
{{- end -}}
{{- $roles := $rolesRaw | default dict -}}
{{- if eq (include "darwin.isTrue" $roles.enabled) "true" -}}
{{- $pg := .Values.postgres | default dict -}}
{{- $kg := .Values.knowledgeGraph | default dict -}}
{{- $pgHost := trim (toString ($pg.host | default "")) -}}
{{- $pgEnabled := eq (include "darwin.isTrue" $pg.enabled) "true" -}}
{{- $kgEnabled := eq (include "darwin.isTrue" $kg.enabled) "true" -}}
{{- $createSecrets := eq (include "darwin.isTrue" $roles.createSecrets) "true" -}}
{{- if not (or $pgEnabled $kgEnabled (ne $pgHost "")) -}}
{{- fail "archive.roles.enabled=true requires postgres.enabled=true, knowledgeGraph.enabled=true, or non-empty postgres.host" -}}
{{- end -}}
{{- if ne (trim (toString ($kg.url | default ""))) "" -}}
{{- fail "archive.roles.enabled=true forbids knowledgeGraph.url (D-1/D-5); use postgres.host + knowledgeGraph.database + archive.roles.kgRw.existingSecret" -}}
{{- end -}}
{{- $iamDb := trim (toString ($pg.iamDatabase | default "darwin_iam")) -}}
{{- $archiveDb := trim (toString ($archive.database | default "darwin_events")) -}}
{{- $kgDb := trim (toString ($kg.database | default "knowledge_graph")) -}}
{{- $sysDbs := list "postgres" "template0" "template1" -}}
{{- $seenDbs := dict -}}
{{- range $dd := list
  (dict "key" "postgres.iamDatabase" "val" $iamDb)
  (dict "key" "archive.database" "val" $archiveDb)
  (dict "key" "knowledgeGraph.database" "val" $kgDb)
-}}
{{- $dbLower := lower $dd.val -}}
{{- if has $dbLower $sysDbs -}}
{{- fail (printf "%s=%q is forbidden: cannot use system database (%s)" $dd.key $dd.val (join ", " $sysDbs)) -}}
{{- end -}}
{{- if hasKey $seenDbs $dbLower -}}
{{- fail (printf "%s=%q collides with %s (databases must be distinct, case-insensitive)" $dd.key $dd.val (get $seenDbs $dbLower)) -}}
{{- end -}}
{{- $_ := set $seenDbs $dbLower $dd.key -}}
{{- end -}}
{{- $roleDefs := list
  (dict "key" "rw" "cfg" ($roles.rw | default dict) "required" true "resolved" (trim (include "darwin.archiveRwSecretName" .)))
  (dict "key" "ro" "cfg" ($roles.ro | default dict) "required" true "resolved" (trim (include "darwin.archiveRoSecretName" .)))
  (dict "key" "kgRw" "cfg" ($roles.kgRw | default dict) "required" $kgEnabled "resolved" (trim (include "darwin.kgRwSecretName" .)))
-}}
{{- $ownerSec := trim (include "darwin.postgresSecretName" .) -}}
{{- $seenUsers := dict -}}
{{- $seenSecs := dict -}}
{{- $reserved := list "darwin" "postgres" "public" -}}
{{- range $rd := $roleDefs -}}
{{- $user := trim (toString ($rd.cfg.user | default "")) -}}
{{- $ext := trim (toString ($rd.cfg.existingSecret | default "")) -}}
{{- $hasPw := and (hasKey $rd.cfg "password") (not (kindIs "invalid" (get $rd.cfg "password"))) -}}
{{- $pwRaw := "" -}}
{{- if $hasPw -}}
{{- $pwRaw = toString (get $rd.cfg "password") -}}
{{- end -}}
{{- $pw := trim $pwRaw -}}
{{- if and (ne $pw "") (or (not $createSecrets) (ne $ext "")) -}}
{{- fail (printf "archive.roles.%s.password must be empty when createSecrets=false or existingSecret is set" $rd.key) -}}
{{- end -}}
{{- if and $createSecrets (ne $pwRaw "") (eq $pw "") -}}
{{- fail (printf "archive.roles.%s.password must not be whitespace-only" $rd.key) -}}
{{- end -}}
{{- if and $rd.required (eq $ext "") (or (not $createSecrets) (ne $pgHost "")) -}}
{{- fail (printf "archive.roles.%s.existingSecret is required when archive.roles.enabled=true with createSecrets=false or external postgres.host" $rd.key) -}}
{{- end -}}
{{- if not (regexMatch "^[a-zA-Z_][a-zA-Z0-9_]{0,62}$" $user) -}}
{{- fail (printf "archive.roles.%s.user=%q is invalid: must match ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$" $rd.key $user) -}}
{{- end -}}
{{- $uLower := lower $user -}}
{{- if or (has $uLower $reserved) (hasPrefix "pg_" $uLower) -}}
{{- fail (printf "archive.roles.%s.user=%q is reserved or matches owner role" $rd.key $user) -}}
{{- end -}}
{{- if hasKey $seenUsers $uLower -}}
{{- fail (printf "archive.roles.%s.user=%q duplicates archive.roles.%s.user (case-insensitive)" $rd.key $user (get $seenUsers $uLower)) -}}
{{- end -}}
{{- $_ := set $seenUsers $uLower $rd.key -}}
{{- if $rd.required -}}
{{- if eq $rd.resolved $ownerSec -}}
{{- fail (printf "archive.roles.%s resolved secret %q collides with owner postgres Secret" $rd.key $rd.resolved) -}}
{{- end -}}
{{- if hasKey $seenSecs $rd.resolved -}}
{{- fail (printf "archive.roles.%s resolved secret %q duplicates archive.roles.%s" $rd.key $rd.resolved (get $seenSecs $rd.resolved)) -}}
{{- end -}}
{{- $_ := set $seenSecs $rd.resolved $rd.key -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{/*
True when Dex is enabled with exactly one connector of type "openshift".
Single-connector OpenShift Dex omits the email_verified claim, so OIDC_REQUIRE_EMAIL_VERIFIED auto-resolves to "false".
*/}}
{{- define "darwin.iamIsSingleOpenshiftDex" -}}
{{- $dex := .Values.dex | default dict -}}
{{- $conns := $dex.connectors | default list -}}
{{- if and ($dex.enabled | default false) (eq (len $conns) 1) -}}
{{- $first := index $conns 0 | default dict -}}
{{- if eq (toString ($first.type | default "")) "openshift" -}}true{{- else -}}false{{- end -}}
{{- else -}}false{{- end -}}
{{- end -}}

{{/*
Resolve OIDC_REQUIRE_EMAIL_VERIFIED: explicit iam.requireVerifiedEmail if non-nil, else auto ("false" only for single-connector OpenShift Dex, "true" otherwise).
*/}}
{{- define "darwin.iamRequireVerifiedEmail" -}}
{{- $iam := .Values.iam | default dict -}}
{{- $explicit := get $iam "requireVerifiedEmail" -}}
{{- if or (kindIs "invalid" $explicit) (eq (toString $explicit) "<nil>") (eq (toString $explicit) "") -}}
{{- if eq (include "darwin.iamIsSingleOpenshiftDex" .) "true" -}}false{{- else -}}true{{- end -}}
{{- else -}}
{{- $reqVerified := eq ($explicit | toString | lower) "true" -}}
{{- if $reqVerified -}}true{{- else -}}false{{- end -}}
{{- end -}}
{{- end -}}
