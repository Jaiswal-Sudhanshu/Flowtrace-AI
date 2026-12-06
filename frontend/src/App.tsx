import { useEffect, useState } from "react";
import { api } from "./api/client";
import { Layout, type SectionId } from "./components/Layout";
import { CounterfactualTwinLab } from "./sections/CounterfactualTwinLab";
import { DatasetExplorer } from "./sections/DatasetExplorer";
import { MethodologyView } from "./sections/MethodologyView";
import { ModelEvaluation } from "./sections/ModelEvaluation";
import { ResearchOverview } from "./sections/ResearchOverview";
import { ValidationLaboratory } from "./sections/ValidationLaboratory";
import type {
  DatasetSummaryItem,
  ExperimentRecord,
  OverviewStats,
} from "./types/api";

export function App() {
  const [section, setSection] = useState<SectionId>("overview");
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummaryItem[]>([]);
  const [experiments, setExperiments] = useState<ExperimentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [backendError, setBackendError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([api.getOverview(), api.getDatasets(), api.getExperiments()])
      .then(([ov, ds, exps]) => {
        if (cancelled) return;
        setOverview(ov);
        setDatasets(ds);
        setExperiments(exps);
        setBackendError(null);
      })
      .catch((err) => {
        if (!cancelled) setBackendError(String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <Layout
      active={section}
      onSelect={setSection}
      overview={overview}
      backendError={backendError}
    >
      {section === "overview" && (
        <ResearchOverview
          overview={overview}
          loading={loading}
          onNavigate={setSection}
        />
      )}
      {section === "explorer" && <DatasetExplorer datasets={datasets} />}
      {section === "twins" && <CounterfactualTwinLab experiments={experiments} />}
      {section === "evaluation" && (
        <ModelEvaluation overview={overview} experiments={experiments} />
      )}
      {section === "validation" && <ValidationLaboratory overview={overview} />}
      {section === "methodology" && (
        <MethodologyView datasets={datasets} experiments={experiments} />
      )}
    </Layout>
  );
}

export default App;
