// Úlohy (identifikace, dofitování, nejistota …): spuštění, sledování průběhu (SSE) ve stavovém řádku, po dokončení
// znovu načíst dotazy prostoru.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { toastError } from "./components/Toasts";
import { isFinal, type JobInfo, request, watchJob } from "./api/client";
import { useT } from "./i18n";
import { type Group, invalidateGroups } from "./queryKeys";
import { useUi } from "./store";

export interface JobOpts { silent?: boolean; groups?: Group[] }

/**
 * Spustí úlohu a počká na její konec (`JobInfo`, i s chybou). Úloha je po celou dobu v úložišti pod svou cestou
 * (`kind`), takže ji tlačítko i stavový řádek ukazují i po přepnutí záložky. Odmítnutí serverem (429, 503) = výjimka.
 */
export function useJobRunner() {
  const qc = useQueryClient();
  const T = useT();
  const { wid, putJob, dropJob } = useUi();
  return useCallback(async (kind: string, body?: unknown, label = "", opts?: JobOpts): Promise<JobInfo> => {
    const t0 = Date.now();
    const j = await request<JobInfo>("POST", `/workspaces/${wid}${kind}`, body);
    const show = (x: JobInfo) => putJob({ ...x, wid, kind, label, t0 });
    show(j);
    return new Promise((resolve) => {
      const finish = (x: JobInfo) => {
        dropJob(x.id);
        if ((x.state === "error" || x.state === "timeout") && !opts?.silent) toastError(new Error(x.error ?? "job_lost"));
        // bez `groups` se znovu načte vše o prostoru
        void (opts?.groups ? invalidateGroups(qc, wid, opts.groups) : qc.invalidateQueries({ queryKey: ["ws", wid] }));
        resolve(x);
      };
      if (isFinal(j)) return finish(j);
      const stop = watchJob(j.id, (x) => {
        if (isFinal(x)) { stop(); finish(x); } else show(x);
      }, () => finish({ ...j, state: "error", error: T("job_lost") }));
    });
  }, [wid, putJob, dropJob, qc, T]);
}
