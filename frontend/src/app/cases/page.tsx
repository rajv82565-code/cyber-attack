import { Suspense } from "react";
import { CasesScreen } from "@/features/cases/CasesScreen";

export default function CasesPage() {
  return (
    <Suspense>
      <CasesScreen />
    </Suspense>
  );
}
