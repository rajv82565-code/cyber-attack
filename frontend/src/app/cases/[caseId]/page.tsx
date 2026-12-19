import { Suspense } from "react";
import { CaseScreen } from "@/features/cases/CaseScreen";

// A route reads the case ID and renders a screen. Nothing else.
export default async function CasePage({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  return (
    <Suspense>
      <CaseScreen caseId={caseId} />
    </Suspense>
  );
}
