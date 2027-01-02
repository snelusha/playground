import { cn } from "@/lib/utils";

const RUN_KEYS = /Mac|iPhone|iPad/.test(navigator.userAgent) ? "⌘ ↵" : "Ctrl ↵";

/**
 * The run shortcut as a keycap. The keys are drawn by CSS so that they stay out
 * of the text content and accessible name of the button that holds them.
 */
export function RunKeycap({ className }: { className?: string }) {
	return (
		<kbd
			data-keys={RUN_KEYS}
			className={cn(
				"inline-flex h-5 items-center border border-current/25 px-1 font-sans text-[11px] font-normal before:content-[attr(data-keys)]",
				className,
			)}
		/>
	);
}
