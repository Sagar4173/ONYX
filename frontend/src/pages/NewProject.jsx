import { FolderPlusIcon } from "@heroicons/react/24/outline";
import { PageContainer, PageHeader } from "../layouts";
import ProjectSetupForm from "../components/projects/ProjectSetupForm";
import { useGitHubCallbackNotice } from "../hooks/useGitHubIntegration";

const NOTICE_CLASS = {
  success:
    "mb-6 rounded-onyx border border-green-500/25 bg-green-500/[0.06] px-3.5 py-3 text-sm text-green-200",
  error:
    "mb-6 rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-3.5 py-3 text-sm text-red-300",
};

const NewProject = () => {
  const notice = useGitHubCallbackNotice();

  return (
    <PageContainer>
      <PageHeader
        title="New Project"
        description="Connect a repository, choose how ONYX scans it, and start tracking its security."
        icon={FolderPlusIcon}
        breadcrumb={["Projects", "New Project"]}
      />
      {notice && (
        <p
          role={notice.kind === "error" ? "alert" : "status"}
          className={NOTICE_CLASS[notice.kind] || NOTICE_CLASS.error}
        >
          {notice.message}
        </p>
      )}
      <ProjectSetupForm mode="create" />
    </PageContainer>
  );
};

export default NewProject;
