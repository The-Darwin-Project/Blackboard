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
Cold-archive PostgreSQL env (darwin_events DB on the shared PG16) for Brain (read-only fallback) and darwin-archivist.
Rendered only when an in-chart or external PostgreSQL is configured.
Usage: {{ include "darwin.archivePgEnv" . | nindent 12 }}
*/}}
{{- define "darwin.archivePgEnv" -}}
{{- $pg := .Values.postgres | default dict -}}
{{- if or $pg.enabled (.Values.knowledgeGraph | default dict).enabled $pg.host -}}
- name: ARCHIVE_PG_HOST
  value: {{ $pg.host | default (printf "%s-kg-postgres" .Release.Name) | quote }}
- name: ARCHIVE_PG_PORT
  value: "5432"
- name: ARCHIVE_PG_DB
  value: {{ (.Values.archive | default dict).database | default "darwin_events" | quote }}
- name: ARCHIVE_PG_USER
  value: "darwin"
- name: ARCHIVE_PG_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "darwin.postgresSecretName" . }}
      key: password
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
Skills Catalog URL env block — included in sidecar containers and Tekton TriggerTemplate.
Gated on .Values.jenkinsObserver.skillsCatalog.url being truthy (independent of .Values.jenkinsObserver.enabled).
*/}}
{{- define "darwin.skillsCatalogEnv" -}}
{{- if and .Values.jenkinsObserver .Values.jenkinsObserver.skillsCatalog .Values.jenkinsObserver.skillsCatalog.url }}
- name: SKILLS_CATALOG_URL
  value: "{{ .Values.jenkinsObserver.skillsCatalog.url }}"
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
{{- fail (printf "sidecars.%s.cliType is 'claude' but modelName=%q is a Gemini model: claude requires a Claude model (e.g. claude-sonnet-5-5)" $role $model) -}}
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
{{- (.Values.postgres | default dict).existingSecret | default ((.Values.knowledgeGraph | default dict).secretName | default (printf "%s-kg-postgres" .Release.Name)) -}}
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
