import type { DemoAccount, DemoStatus } from "@/api/types"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemGroup,
  ItemTitle,
} from "@/components/ui/item"
import { Spinner } from "@/components/ui/spinner"
import { useEnter } from "@/features/demo/queries"

const does: Record<DemoAccount, string> = {
  "privacy-officer": "Works the flagged cases and decides each one.",
  administrator: "Reads the access log and runs the rules.",
  patient: "Sees who opened his chart, by role.",
}

/** K2: in demo mode the login page offers each demo account, entered with
 *  one click instead of an emailed link the visitor can't receive. */
export function DemoLogin({ status }: { status: DemoStatus }) {
  const enter = useEnter()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="font-heading text-xl font-semibold">Try the demo</CardTitle>
        <CardDescription>
          Enter as any of these made-up people. In real use each logs in with an emailed link.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <ItemGroup className="gap-2">
          {status.accounts.map(({ account, name, role }) => (
            <Item key={account} variant="outline" size="sm">
              <ItemContent>
                <ItemTitle>{role}</ItemTitle>
                <ItemDescription>
                  {name}. {does[account]}
                </ItemDescription>
              </ItemContent>
              <ItemActions>
                <Button
                  size="sm"
                  aria-label={`Enter as the ${role.toLowerCase()}`}
                  onClick={() => enter.mutate(account)}
                  disabled={enter.isPending}
                >
                  {enter.isPending && enter.variables === account ? (
                    <Spinner data-icon="inline-start" />
                  ) : null}
                  Enter
                </Button>
              </ItemActions>
            </Item>
          ))}
        </ItemGroup>
        {enter.isError ? (
          <Alert variant="destructive">
            <AlertDescription>{enter.error.message}</AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  )
}
