import { TextLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";

export function CompanyTable({ companies }: { companies: Schemas["CompanyItem"][] }) {
  if (companies.length === 0) {
    return <p className="p-3 text-sm text-muted-foreground">No company matches.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Ticker</TableHead>
          <TableHead>Company</TableHead>
          <TableHead>Sector</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {companies.map((company) => (
          <TableRow key={company.ticker}>
            <TableCell className="font-medium">
              <TextLink href={`/companies/${company.ticker}`}>{company.ticker}</TextLink>
            </TableCell>
            <TableCell>{company.name ?? "—"}</TableCell>
            <TableCell>{company.sector ?? "—"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
