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

const VALID_SECTIONS: SectionId[] = [
  "overview",
  "explorer",
  "twins",
  "evaluation",
  "validation",
  "methodology",
];

function sectionFromPathname(pathname: string): SectionId {
  const seg = pathname.replace(/^\/+|\/+$/g, "").split("/")[0]?.toLowerCase();
  if (seg && (VALID_SECTIONS as string[]).includes(seg)) {
    return seg as SectionId;
  }
  return "overview";
}

function pathForSection(sec: SectionId): string {
  return sec === "overview" ? "/" : `/${sec}`;
}

export function App() {
  const [section, setSection] = useState<SectionId>(() =>
    sectionFromPathname(window.location.pathname),
  );
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummaryItem[]>([]);
  const [experiments, setExperiments] = useState<ExperimentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [backendError, setBackendError] = useState<string | null>(null);

  const navigate = (next: SectionId) => {
    setSection(next);
    const targetPath = pathForSection(next);
    if (window.location.pathname !== targetPath) {
      window.history.pushState(null, "", targetPath);
    }
  };

  useEffect(() => {
    const onPopState = () => {
      setSection(sectionFromPathname(window.location.pathname));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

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
      onSelect={navigate}
      overview={overview}
      backendError={backendError}
    >
      {section === "overview" && (
        <ResearchOverview
          overview={overview}
          loading={loading}
          onNavigate={navigate}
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
