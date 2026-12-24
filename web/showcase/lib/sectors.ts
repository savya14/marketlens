/**
 * What a sector is, and what its companies do, in our own words. The sectors are those of config/universe.yaml. Each
 * word that names a product or a business is in the newest annual report of its company; a test checks that no company
 * and no sector is missing here. Nothing here says how a company is doing: that is for the figures.
 */

export type AboutSector = {
  /** What its companies sell. */
  what: string;
  /** What to know before one compares their figures. */
  reading: { title: string; text: string }[];
};

export const ABOUT_SECTORS: Record<string, AboutSector> = {
  "Communication Services": {
    what: "Search, social networks, streaming and phone networks: what people use to find, watch and talk.",
    reading: [
      {
        title: "Two ways to earn",
        text: "Alphabet and Meta earn mostly from advertising. Netflix and Verizon earn mostly from customers who pay every month.",
      },
      {
        title: "Networks need a lot of capital",
        text: "Verizon owns cables, antennas and radio licenses. That is one reason why its total assets are large beside its revenue.",
      },
    ],
  },
  "Consumer Discretionary": {
    what: "Shops, cars and restaurants: what people buy when they have money to spare, and can put off when they do not.",
    reading: [
      {
        title: "Years that end in winter",
        text: "Home Depot and TJX close their fiscal year around the end of January, after the holiday season. The others close it with December.",
      },
      {
        title: "Amazon is more than a shop",
        text: "It counts as a retailer, but its figures also include its cloud business, AWS.",
      },
    ],
  },
  "Consumer Staples": {
    what: "Food, drinks, household goods and tobacco: what people buy again and again.",
    reading: [
      {
        title: "Shops and brands are different",
        text: "Walmart and Costco pay most of what they take in to their suppliers. So a much larger revenue does not mean a much larger net income.",
      },
      {
        title: "Four different year ends",
        text: "The fiscal years here end in January, June, August or December. The same year is not the same twelve months.",
      },
    ],
  },
  Energy: {
    what: "Oil and gas: finding it, bringing it up, and turning it into fuel.",
    reading: [
      {
        title: "The price of oil decides a lot",
        text: "Revenue rises and falls with the prices of oil, gas and fuel, also when a company sells the same amount. One year can look very different from the next.",
      },
      {
        title: "Not the same business",
        text: "ConocoPhillips produces oil and gas, Marathon Petroleum refines it, and Chevron does both.",
      },
    ],
  },
  Financials: {
    what: "Banks, insurance and payment networks: companies whose product is money itself.",
    reading: [
      {
        title: "Banks have very large balance sheets",
        text: "The loans that a bank gives are its assets, and the deposits that it holds are its liabilities. So total assets are many times its revenue.",
      },
      {
        title: "Visa and Mastercard do not lend",
        text: "They run the networks between banks and shops. The banks give the cards and carry the loans, so the two look small beside a bank.",
      },
    ],
  },
  "Health Care": {
    what: "Medicines, medical devices, laboratories and health insurance.",
    reading: [
      {
        title: "Research comes first",
        text: "Drug makers spend for years before a medicine is sold. Such costs are one reason why net income can jump from year to year.",
      },
      {
        title: "An insurer is something else",
        text: "Most of UnitedHealth's revenue is premiums, and most of that pays for care. So its revenue is large beside its net income.",
      },
    ],
  },
  Industrials: {
    what: "Machines, engines and electrical equipment, mostly sold to other companies and to governments.",
    reading: [
      {
        title: "Some also lend money",
        text: "Caterpillar and Deere finance the machines that they sell. Those loans, and the debt behind them, are in their balance sheets.",
      },
      {
        title: "Service after the sale",
        text: "An aircraft engine is repaired for decades. For GE Aerospace, service brings in more than new engines do.",
      },
    ],
  },
  "Information Technology": {
    what: "Chips, devices, software and the networks between them.",
    reading: [
      {
        title: "The years do not line up",
        text: "Apple's fiscal year ends in September, Microsoft's in June and NVIDIA's in January. The same fiscal year can be almost a year apart.",
      },
      {
        title: "Who designs and who makes",
        text: "NVIDIA and AMD design chips and let others make them. Intel and Micron run their own factories, which shows in their capex.",
      },
    ],
  },
  Materials: {
    what: "What other industries start with: metals from mines, and gases such as oxygen and nitrogen.",
    reading: [
      {
        title: "A price that nobody here sets",
        text: "Newmont sells gold at the market price. When that price moves, its revenue moves with it, also if it mines the same amount.",
      },
      {
        title: "Gas by contract",
        text: "Linde sells much of its gas under long contracts, from plants that stand beside its customers.",
      },
    ],
  },
  "Real Estate": {
    what: "Companies that own buildings and live from the rent.",
    reading: [
      {
        title: "Why it pays out so much",
        text: "Welltower is a real estate investment trust. By US law, it must pay out at least 90% of its taxable income as dividends.",
      },
      {
        title: "Net income tells only a part",
        text: "Buildings lose value in the books every year, also when nothing is paid for it. So operating cash flow can be much larger than net income.",
      },
    ],
  },
  Utilities: {
    what: "Electricity and gas for homes and companies.",
    reading: [
      {
        title: "Built with borrowed money",
        text: "Power plants and lines cost a lot and last for decades. So assets and long-term debt are large beside revenue.",
      },
      {
        title: "Prices are not free",
        text: "In much of their business, public regulators decide what customers pay.",
      },
    ],
  },
};

/** What each company does, in one sentence. */
export const WHAT_THEY_DO: Record<string, string> = {
  AAPL: "Makes the iPhone, the Mac and the iPad, and sells services such as the App Store.",
  ABBV: "Develops medicines such as Skyrizi and Rinvoq, and sells Botox.",
  AMD: "Designs processors and graphics chips: EPYC, Ryzen and Radeon.",
  AMZN: "Runs the online store, and the cloud business AWS.",
  AVGO: "Designs chips for networks and data centers, and sells the software of VMware.",
  BAC: "A bank for households and companies. Its wealth business is Merrill.",
  "BRK-B": "Owns the insurer GEICO, the railroad BNSF and many other companies.",
  CAT: "Makes machines for construction and mining, engines and locomotives.",
  COP: "Finds and produces oil and natural gas.",
  COST: "Runs warehouses for members, who pay a fee to shop there.",
  CSCO: "Makes the equipment that networks run on, and sells security and Splunk software.",
  CVX: "Produces oil and natural gas, and refines and sells fuels.",
  DE: "Makes tractors, combines and machines for construction and forestry.",
  ETN: "Makes equipment that distributes and controls electrical power.",
  GE: "Makes engines for commercial and military aircraft, and services them.",
  GOOGL: "Runs Google Search, YouTube, Android and Google Cloud.",
  GS: "An investment bank: it advises companies, trades securities and manages assets.",
  HD: "Sells building materials and tools in its home improvement stores.",
  INTC: "Designs processors for PCs and servers, and makes them in its own factories.",
  JNJ: "Develops medicines, and makes medical devices for surgery, the heart and the eyes.",
  JPM: "A bank for households under the name Chase, and an investment bank for companies.",
  KO: "Owns drinks such as Coca-Cola, Sprite and Fanta.",
  LIN: "Sells industrial gases such as oxygen, nitrogen and hydrogen.",
  LLY: "Develops medicines such as Mounjaro and Zepbound.",
  LRCX: "Builds the machines that chip makers use to coat, etch and clean wafers.",
  MA: "Runs a payment network between banks, shops and people with a card.",
  MCD: "Runs McDonald's restaurants. Most of them belong to franchisees.",
  META: "Runs Facebook, Instagram and WhatsApp, and earns from advertising.",
  MPC: "Refines crude oil into fuels, and controls the pipeline company MPLX.",
  MRK: "Develops medicines and vaccines such as Keytruda and Gardasil.",
  MS: "An investment bank that also manages the wealth of private clients.",
  MSFT: "Sells Windows, Office and the Azure cloud, and owns LinkedIn and Xbox.",
  MU: "Makes memory chips: DRAM and NAND.",
  NEE: "Owns the Florida utility FPL, and builds wind, solar and battery plants.",
  NEM: "Mines gold, and also copper, silver, lead and zinc.",
  NFLX: "Streams series, films and games to paying members.",
  NVDA: "Designs chips and systems for data centers, gaming and cars.",
  PG: "Makes household brands such as Tide, Pampers and Gillette.",
  PLTR: "Builds data software for governments and companies: Gotham and Foundry.",
  PM: "Sells Marlboro outside the US, and smoke-free products such as IQOS and ZYN.",
  RTX: "Builds Pratt & Whitney engines, Collins aircraft systems and Raytheon defense systems.",
  SO: "Owns electric and gas utilities, among them Georgia Power.",
  TJX: "Sells clothing and home goods at a discount in T.J. Maxx, Marshalls and HomeGoods.",
  TMO: "Sells instruments, chemicals and services to laboratories.",
  TSLA: "Makes electric cars, and batteries that store energy.",
  UNH: "Runs the health insurer UnitedHealthcare and the health services company Optum.",
  V: "Runs a payment network between banks, shops and people with a card.",
  VZ: "Sells wireless service and home internet in the US.",
  WELL: "Owns housing for older people, and buildings for medical care.",
  WMT: "Runs Walmart stores and Sam's Club warehouses.",
};
