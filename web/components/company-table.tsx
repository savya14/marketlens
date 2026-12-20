import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { components } from "@/lib/api/schema";

type Company = components["schemas"]["CompanyItem"];

export function CompanyTable({ companies }: { companies: Company[] }) {
  if (companies.length === 0) {
    return <p className="text-muted-foreground">No companies yet.</p>;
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
            <TableCell className="font-medium">{company.ticker}</TableCell>
            <TableCell>{company.name ?? "—"}</TableCell>
            <TableCell>{company.sector ?? "—"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
