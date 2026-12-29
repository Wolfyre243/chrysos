import { Button } from "@/components/ui/button";

import { useAppUpdate } from "../state/use-app-update";

/** Offers to reload once a new version of Chrysos is ready. */
export function UpdatePrompt() {
  const { isReady, dismiss, reload } = useAppUpdate();

  return (
    // Always present, so screen readers announce the message when it appears.
    <div
      role='status'
      className='fixed inset-x-4 bottom-4 z-50 sm:left-auto sm:max-w-sm'
    >
      {isReady && (
        <div className='bg-popover text-popover-foreground flex flex-col gap-3 rounded-lg border p-4 shadow-lg'>
          <div>
            <p className='font-medium'>A new version is ready</p>
            <p className='text-muted-foreground text-sm'>
              Reload to use it. Anything you haven&apos;t saved will be lost.
            </p>
          </div>
          <div className='flex justify-end gap-2'>
            <Button variant='ghost' onClick={dismiss}>
              Later
            </Button>
            <Button onClick={() => void reload()}>Reload</Button>
          </div>
        </div>
      )}
    </div>
  );
}
