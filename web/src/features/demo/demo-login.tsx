import { zodResolver } from "@hookform/resolvers/zod"
import { CheckIcon, ListChecksIcon, ShieldCheckIcon, UserRoundIcon } from "lucide-react"
import { useId, useRef, useState } from "react"
import { useForm, useWatch } from "react-hook-form"
import { z } from "zod"

import type { DemoAccount, DemoAccountView, DemoLoginRequest, DemoStatus } from "@/api/types"
import { SaveError } from "@/components/save-error"
import { Button } from "@/components/ui/button"
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { useDemoLogin } from "@/features/demo/queries"

const schema = z.object({
  email: z.string().trim().min(1, "Enter the demo account's email."),
  password: z.string().min(1, "Enter the password."),
})

const marks: Record<DemoAccount, typeof ShieldCheckIcon> = {
  "privacy-officer": ShieldCheckIcon,
  administrator: ListChecksIcon,
  patient: UserRoundIcon,
}

/** K2: the login page in demo mode: an email and password form instead of
 *  the emailed link a visitor can't receive, and the demo accounts beneath
 *  it. Choosing an account fills the form; logging in stays the visitor's own
 *  step. The API checks the pair (K9). */
export function DemoLogin({ status }: { status: DemoStatus }) {
  const logIn = useDemoLogin()
  const form = useForm<DemoLoginRequest>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  })
  const submit = useRef<HTMLButtonElement>(null)
  const [filled, setFilled] = useState("")
  const { errors } = form.formState
  const [email, password] = useWatch({ control: form.control, name: ["email", "password"] })
  const chosen = password === status.password ? email : undefined

  function fill(account: DemoAccountView) {
    form.setValue("email", account.email)
    form.setValue("password", status.password)
    form.clearErrors()
    logIn.reset()
    setFilled(`${account.name}'s email and password are filled in.`)
    submit.current?.focus()
  }

  return (
    <div className="overflow-hidden rounded-lg bg-card text-card-foreground shadow-[0_16px_40px_-16px_oklch(0.12_0.01_260/0.7)]">
      <div className="flex flex-col gap-5 p-5 sm:p-7">
        <div className="flex flex-col gap-1.5">
          <h1 className="font-heading text-2xl font-semibold tracking-tight">Log in</h1>
          <p className="text-sm text-pretty text-muted-foreground">
            Try the clinic as its privacy officer, its administrator or a patient. Choose a demo
            account below to fill this in.
          </p>
        </div>
        <form onSubmit={form.handleSubmit((values) => logIn.mutate(values))} noValidate>
          <FieldGroup className="gap-4">
            <Field data-invalid={errors.email ? true : undefined}>
              <FieldLabel htmlFor="demo-email">Email</FieldLabel>
              <Input
                id="demo-email"
                type="email"
                autoComplete="username"
                spellCheck={false}
                className="h-10"
                aria-invalid={errors.email ? true : undefined}
                {...form.register("email")}
              />
              <FieldError errors={[errors.email]} />
            </Field>
            <Field data-invalid={errors.password ? true : undefined}>
              <FieldLabel htmlFor="demo-password">Password</FieldLabel>
              <Input
                id="demo-password"
                type="password"
                autoComplete="current-password"
                className="h-10"
                aria-invalid={errors.password ? true : undefined}
                {...form.register("password")}
              />
              <FieldError errors={[errors.password]} />
            </Field>
            {logIn.isError ? <SaveError error={logIn.error} /> : null}
            <Button
              ref={submit}
              type="submit"
              size="lg"
              className="mt-1 h-10 w-full"
              disabled={logIn.isPending}
            >
              {logIn.isPending ? <Spinner data-icon="inline-start" /> : null}
              {logIn.isPending ? "Logging in…" : "Log in"}
            </Button>
          </FieldGroup>
        </form>
        <p aria-live="polite" className="sr-only">
          {filled}
        </p>
      </div>
      <DemoAccounts status={status} chosen={chosen} onChoose={fill} />
    </div>
  )
}

/** The demo accounts, in the second layer beneath the form: each one a
 *  button that fills the form with its email and the demo password, marked
 *  once the form holds them. */
function DemoAccounts({
  status,
  chosen,
  onChoose,
}: {
  status: DemoStatus
  chosen?: string
  onChoose: (account: DemoAccountView) => void
}) {
  return (
    <section
      aria-labelledby="demo-accounts"
      className="flex flex-col gap-3 border-t bg-secondary px-5 py-5 sm:px-7"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="demo-accounts" className="text-sm font-semibold">
          Demo accounts
        </h2>
        <p className="text-xs text-muted-foreground">Made-up clinic</p>
      </div>
      <ul className="flex flex-col divide-y overflow-hidden rounded-md border bg-card">
        {status.accounts.map((account) => (
          <li key={account.account}>
            <AccountButton
              account={account}
              password={status.password}
              chosen={account.email === chosen}
              onChoose={onChoose}
            />
          </li>
        ))}
      </ul>
    </section>
  )
}

function AccountButton({
  account,
  password,
  chosen,
  onChoose,
}: {
  account: DemoAccountView
  password: string
  chosen: boolean
  onChoose: (account: DemoAccountView) => void
}) {
  const details = useId()
  const Mark = marks[account.account]
  return (
    <button
      type="button"
      aria-label={`Use ${account.name}'s account (${account.role.toLowerCase()})`}
      aria-describedby={details}
      onClick={() => onChoose(account)}
      data-chosen={chosen ? true : undefined}
      className="group flex w-full items-start gap-3 px-3.5 py-3 text-left transition-colors duration-150 outline-none hover:bg-muted focus-visible:relative focus-visible:z-10 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset data-chosen:bg-tag-soft sm:px-4"
    >
      <span
        aria-hidden
        className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-secondary text-foreground ring-1 ring-border group-data-chosen:bg-tag group-data-chosen:text-tag-foreground group-data-chosen:ring-tag-edge"
      >
        <Mark className="size-4" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex flex-wrap items-baseline gap-x-2">
          <span className="font-semibold">{account.name}</span>
          <span className="text-sm text-muted-foreground">{account.role}</span>
        </span>
        <span id={details} className="flex flex-col text-sm">
          <span className="[overflow-wrap:anywhere]">{account.email}</span>{" "}
          <span className="text-muted-foreground">
            Password <span className="text-foreground">{password}</span>
          </span>
        </span>
      </span>
      {chosen ? (
        <span
          key="filled"
          aria-hidden
          className="flex items-center gap-1 self-center text-sm font-semibold text-tag-foreground"
        >
          <CheckIcon className="size-4" />
          <span className="hidden sm:inline">Filled in</span>
        </span>
      ) : (
        <span
          key="fill"
          aria-hidden
          className="hidden self-center text-sm font-semibold opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100 sm:inline"
        >
          Fill in
        </span>
      )}
    </button>
  )
}
