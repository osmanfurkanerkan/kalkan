{{- define "kalkan.labels" -}}
app.kubernetes.io/part-of: kalkan
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}
