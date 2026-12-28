import { CircleAlert, CircleCheck, LoaderCircle, Unplug } from "lucide-react";
import type { ReactNode } from "react";

import { getErrorBody } from "@/lib/api-error";

import type { NotReadyDTO } from "../health.dto";
import { useGetReadinessQuery } from "../state/health-api-slice";

const POLLING_INTERVAL = 10_000;

const DEPENDENCY_NAMES: Record<string, string> = {
  postgres: "Postgres",
  redis: "Redis",
};

/** Says whether Chrysos is working, and what is wrong when it isn't. */
export function ServerStatus() {
  const { data, error } = useGetReadinessQuery(undefined, {
    pollingInterval: POLLING_INTERVAL,
    refetchOnMountOrArgChange: true,
  });

  // `data` keeps the last success after a failure, so `error` comes first.
  if (error) {
    const body = getErrorBody(error);
    if (!body) {
      return (
        <StatusMessage
          icon={<Unplug className='text-destructive' />}
          title="Can't reach the server"
          description='Chrysos will keep trying.'
        />
      );
    }
    if (body.code === "not_ready") {
      return (
        <StatusMessage
          icon={<CircleAlert className='text-destructive' />}
          title={`Not reachable: ${listFailed(body as NotReadyDTO)}`}
          description="The server is running but can't reach everything it needs."
        />
      );
    }
    return (
      <StatusMessage
        icon={<CircleAlert className='text-destructive' />}
        title='Something went wrong on the server'
        description={body.message}
      />
    );
  }

  if (data) {
    return (
      <StatusMessage
        icon={<CircleCheck />}
        title='Everything is working'
        description='The server, Postgres and Redis are all reachable.'
      />
    );
  }

  return (
    <StatusMessage
      icon={<LoaderCircle className='animate-spin' />}
      title='Checking the server'
    />
  );
}

function listFailed({ details }: NotReadyDTO) {
  return Object.keys(details)
    .filter((name) => details[name] === "failed")
    .map((name) => DEPENDENCY_NAMES[name] ?? name)
    .join(" and ");
}

interface StatusMessageProps {
  icon: ReactNode;
  title: string;
  description?: string;
}

function StatusMessage({ icon, title, description }: StatusMessageProps) {
  return (
    <div role='status' className='flex items-start gap-3'>
      <span aria-hidden className='mt-0.5'>
        {icon}
      </span>
      <div>
        <p className='font-medium'>{title}</p>
        {description && <p className='text-muted-foreground'>{description}</p>}
      </div>
    </div>
  );
}
