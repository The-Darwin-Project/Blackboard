// BlackBoard/ui/src/api/argocd.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; all ArgoCD instance admin calls delegate to fetchApi() using snake_case contracts.
// 2. [Security]: Never accept or transmit plaintext ArgoCD tokens/passwords -- K8s secret_name pointer only.
import { fetchApi } from './client';
import type {
  ArgoCDInstance,
  ArgoCDInstanceCreateInput,
  ArgoCDInstanceUpdateInput,
  ArgoCDTestResult,
} from './types';

const BASE = '/api/admin/argocd-instances';
const enc = encodeURIComponent;

export const fetchArgoCDInstances = (): Promise<ArgoCDInstance[]> =>
  fetchApi<ArgoCDInstance[]>(BASE);

export const createArgoCDInstance = (body: ArgoCDInstanceCreateInput): Promise<ArgoCDInstance> =>
  fetchApi<ArgoCDInstance>(BASE, {
    method: 'POST',
    body: JSON.stringify(body),
  });

export const updateArgoCDInstance = (
  slug: string,
  body: ArgoCDInstanceUpdateInput,
): Promise<ArgoCDInstance> =>
  fetchApi<ArgoCDInstance>(`${BASE}/${enc(slug)}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  });

export const deleteArgoCDInstance = (slug: string): Promise<{ status: string; deleted: string }> =>
  fetchApi<{ status: string; deleted: string }>(`${BASE}/${enc(slug)}`, {
    method: 'DELETE',
  });

export const testArgoCDInstance = (slug: string): Promise<ArgoCDTestResult> =>
  fetchApi<ArgoCDTestResult>(`${BASE}/${enc(slug)}/test`, {
    method: 'POST',
  });
