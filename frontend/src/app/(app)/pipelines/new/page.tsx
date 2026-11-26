"use client";

import { PipelineEditor } from "@/components/nexus/pipeline-editor";
import { PageHeader } from "@/components/nexus/ui";

export default function NewPipelinePage() {
  return (
    <div className="space-y-6">
      <PageHeader title="New pipeline" description="Defaults reproduce the recommended hybrid configuration: dense + BM25 fused with RRF, then a local cross-encoder reranker." />
      <PipelineEditor />
    </div>
  );
}
