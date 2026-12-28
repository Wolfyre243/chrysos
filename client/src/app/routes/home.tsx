import { ServerStatus } from "@/features/health/components/server-status";

export default function Home() {
  return (
    <div className='container mx-auto flex flex-col gap-6 p-4 pt-16'>
      <h1 className='font-heading text-3xl font-semibold'>Chrysos</h1>
      <ServerStatus />
    </div>
  );
}
