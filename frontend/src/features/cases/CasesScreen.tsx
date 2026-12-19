"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { AsyncPanel } from "@/components/feedback/AsyncPanel";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { ApiError, type CaseOut } from "@/lib/api/client";
import { formatTime } from "@/lib/formatTime";
import { useCaseList, useCreateCase } from "@/features/cases/api/caseQueries";
import { useSession } from "@/features/session/useSession";

const schema = z.object({
  title: z.string().trim().min(3, "Give the case a title of at least 3 characters.").max(200),
  description: z.string().max(2000).optional(),
});
type FormValues = z.infer<typeof schema>;

const STATUSES = [
  { id: "", label: "All" },
  { id: "open", label: "Open" },
  { id: "in_review", label: "In review" },
  { id: "closed", label: "Closed" },
];

export function CasesScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const status = params.get("status") ?? "";
  const list = useCaseList(status || undefined);
  const session = useSession();
  const create = useCreateCase();
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { title: "" } });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const created = await create.mutateAsync(values);
      router.push(`/cases/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        for (const [field, message] of Object.entries(err.fieldErrors())) {
          form.setError(field as keyof FormValues, { message });
        }
      }
    }
  });

  const canCreate = session.data?.role === "analyst" || session.data?.role === "administrator";

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <section aria-labelledby="cases-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h1 id="cases-heading" className="text-xl font-semibold tracking-tight">
            Cases
          </h1>
          <div role="group" aria-label="Filter by status" className="flex gap-1">
            {STATUSES.map((s) => (
              <button
                key={s.id}
                aria-pressed={status === s.id}
                className={`rounded px-2 py-1 text-xs ${status === s.id ? "bg-ink text-white" : "bg-white border border-line"}`}
                onClick={() => router.replace(s.id ? `/cases?status=${s.id}` : "/cases")}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
        <AsyncPanel
          isLoading={list.isLoading}
          error={list.error}
          data={list.data}
          onRetry={() => list.refetch()}
        >
          {(page) => (
            <DataTable<CaseOut>
              caption="Cases you can access"
              rows={page.items}
              rowKey={(c) => c.id}
              onSelect={(c) => router.push(`/cases/${c.id}`)}
              empty="No cases match this filter."
              columns={[
                {
                  key: "title",
                  header: "Title",
                  render: (c) => (
                    <Link href={`/cases/${c.id}`} className="font-medium hover:underline">
                      {c.title}
                    </Link>
                  ),
                },
                { key: "status", header: "Status", render: (c) => c.status.replace("_", " ") },
                { key: "access", header: "Your access", render: (c) => c.my_permission },
                { key: "created", header: "Created", render: (c) => formatTime(c.created_at) },
              ]}
            />
          )}
        </AsyncPanel>
      </section>

      {canCreate && (
        <section aria-labelledby="new-case" className="h-fit rounded-lg border border-line bg-panel p-4">
          <h2 id="new-case" className="font-semibold">
            New case
          </h2>
          <form onSubmit={onSubmit} className="mt-3 space-y-3" noValidate>
            <div>
              <label htmlFor="title" className="block text-sm font-medium">
                Title
              </label>
              <input
                id="title"
                className="mt-1 w-full rounded-md border border-line px-2 py-1.5 text-sm"
                aria-invalid={!!form.formState.errors.title}
                aria-describedby={form.formState.errors.title ? "title-error" : undefined}
                {...form.register("title")}
              />
              {form.formState.errors.title && (
                <p id="title-error" className="mt-1 text-xs text-rejected">
                  {form.formState.errors.title.message}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="description" className="block text-sm font-medium">
                Description <span className="font-normal text-slate-500">(optional)</span>
              </label>
              <textarea
                id="description"
                rows={3}
                className="mt-1 w-full rounded-md border border-line px-2 py-1.5 text-sm"
                {...form.register("description")}
              />
            </div>
            {create.error && !(create.error instanceof ApiError && Object.keys(create.error.fieldErrors()).length) && (
              <p role="alert" className="text-xs text-rejected">
                {create.error.message}
              </p>
            )}
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? "Creating…" : "Create case"}
            </Button>
          </form>
        </section>
      )}
    </div>
  );
}
