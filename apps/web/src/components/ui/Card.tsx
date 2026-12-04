import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-lg border border-line bg-surface shadow-[0_1px_0_rgba(20,25,43,0.03)]", className)} {...props} />;
}

export function CardHeader({ title, description, actions, className, id }: { title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; className?: string; id?: string }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-2 border-b border-line px-4 py-3", className)}>
      <div className="min-w-0">
        <h2 id={id} className="text-sm font-semibold text-ink">{title}</h2>
        {description ? <p className="mt-0.5 text-xs text-ink-3">{description}</p> : null}
      </div>
      {actions}
    </div>
  );
}
