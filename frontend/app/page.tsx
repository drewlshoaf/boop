"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

type Role = "buyer" | "seller";

type Property = {
  id: string;
  address_line1: string;
  city: string;
  region: string;
  property_type: string;
  list_price: number;
  bedrooms: number | null;
  bathrooms: number | null;
  interior_sqft: number | null;
  features: string[];
  description: string | null;
};

type Agent = {
  id: string;
  party_id: string;
  name: string;
  role: Role;
  patience: number;
  aggressiveness: number;
  strategy: Record<string, unknown>;
  owner: { id: string; name: string } | null;
};

type Catalog = {
  properties: Property[];
  agents: Agent[];
  stats: { buyers: number; sellers: number; properties: number; negotiations: number };
};

type Participant = {
  id: string;
  agent_id: string;
  side: Role;
  is_primary: boolean;
};

type Offer = {
  id: string;
  participant_id: string;
  amount: number;
  currency: string;
  status: string;
  kind: string;
  financing: string | null;
  earnest_money: number | null;
  closing_date: string | null;
  contingencies: string[];
  created_at: string;
};

type Action = {
  id: string;
  participant_id: string;
  kind: string;
  payload: Record<string, string | number | string[] | null>;
  rationale: string;
  status: string;
  requested_at: string;
};

type Event = {
  id: number;
  sequence: number;
  event_type: string;
  participant_id: string | null;
  payload: Record<string, string | number | null>;
  created_at: string;
};

type Negotiation = {
  id: string;
  property_id: string;
  title: string;
  status: string;
  round_number: number;
  max_rounds: number;
  participants: Participant[];
  offers: Offer[];
  actions: Action[];
  demo?: { human_party_id: string; human_agent_id: string };
};

const api = async <T,>(path: string, options?: RequestInit): Promise<T> => {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { "content-type": "application/json", ...(options?.headers || {}) },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail || "Something interrupted the negotiation.");
  }
  return response.json();
};

const money = (value: number | string | null | undefined) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(Number(value || 0));

const shortTime = (value: string) =>
  new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" }).format(
    new Date(value),
  );

const labelize = (value: string) =>
  value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

const loadDeal = async (id: string) => {
  const [deal, approvals, history] = await Promise.all([
    api<Negotiation>(`/v1/negotiations/${id}`),
    api<Action[]>(`/v1/negotiations/${id}/approvals`),
    api<Event[]>(`/v1/negotiations/${id}/events`),
  ]);
  return { deal, approvals, history };
};

export default function Home() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [negotiation, setNegotiation] = useState<Negotiation | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [pending, setPending] = useState<Action[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [role, setRole] = useState<Role>("buyer");
  const [humanName, setHumanName] = useState("Alex Morgan");
  const [agentName, setAgentName] = useState("Scout");
  const [propertyId, setPropertyId] = useState("");
  const [patience, setPatience] = useState(68);
  const [aggressiveness, setAggressiveness] = useState(57);
  const [priceLimit, setPriceLimit] = useState("");
  const [financing, setFinancing] = useState("conventional");
  const [closingDays, setClosingDays] = useState("30");
  const [contingencyPosture, setContingencyPosture] = useState("balanced");
  const [earnestPct, setEarnestPct] = useState("2");
  const [competitors, setCompetitors] = useState("2");

  useEffect(() => {
    api<Catalog>("/v1/catalog")
      .then((data) => {
        setCatalog(data);
        if (data.properties[0]) {
          setPropertyId(data.properties[0].id);
          setPriceLimit(String(Math.round(data.properties[0].list_price * 0.98)));
        }
      })
      .catch((cause) => setError(cause.message));
  }, []);

  const selectedProperty = useMemo(
    () => catalog?.properties.find((item) => item.id === propertyId) || null,
    [catalog, propertyId],
  );

  const selectProperty = (id: string) => {
    setPropertyId(id);
    const property = catalog?.properties.find((item) => item.id === id);
    if (property) {
      setPriceLimit(
        String(Math.round(property.list_price * (role === "buyer" ? 0.98 : 0.92))),
      );
    }
  };

  const switchRole = (nextRole: Role) => {
    setRole(nextRole);
    if (selectedProperty) {
      setPriceLimit(
        String(Math.round(selectedProperty.list_price * (nextRole === "buyer" ? 0.98 : 0.92))),
      );
    }
  };

  useEffect(() => {
    if (!negotiation?.id || negotiation.status !== "active") return;
    const id = negotiation.id;
    const update = () => {
      loadDeal(id)
        .then(({ deal, approvals, history }) => {
          setNegotiation((current) => ({ ...deal, demo: current?.demo }));
          setPending(approvals);
          setEvents(history);
        })
        .catch((cause) => setError(cause.message || "Unable to refresh the deal."));
    };
    const kickoff = window.setTimeout(update, 0);
    const timer = window.setInterval(update, 1400);
    return () => {
      window.clearTimeout(kickoff);
      window.clearInterval(timer);
    };
  }, [negotiation?.id, negotiation?.status]);

  const startDeal = async (event: FormEvent) => {
    event.preventDefault();
    if (!propertyId || !priceLimit) return;
    setBusy(true);
    setError("");
    try {
      const deal = await api<Negotiation>("/v1/demo/deals", {
        method: "POST",
        body: JSON.stringify({
          property_id: propertyId,
          role,
          human_name: humanName,
          agent_name: agentName,
          patience,
          aggressiveness,
          price_limit: priceLimit,
          competitor_count: Number(competitors),
          strategy: {
            financing,
            closing_days: Number(closingDays),
            contingency_posture: contingencyPosture,
            earnest_money_pct: Number(earnestPct),
          },
        }),
      });
      setNegotiation(deal);
      setPending([]);
      setEvents([]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to start the deal.");
    } finally {
      setBusy(false);
    }
  };

  const agentById = new Map<string, Agent>();
  catalog?.agents.forEach((agent) => agentById.set(agent.id, agent));
  if (negotiation?.demo) {
    agentById.set(negotiation.demo.human_agent_id, {
      id: negotiation.demo.human_agent_id,
      party_id: negotiation.demo.human_party_id,
      name: agentName,
      role,
      patience,
      aggressiveness,
      strategy: {},
      owner: { id: negotiation.demo.human_party_id, name: humanName },
    });
  }
  const participantById = new Map(
    negotiation?.participants.map((item) => [item.id, item]) || [],
  );

  const agentForParticipant = (participantId: string | null) => {
    if (!participantId) return null;
    const participant = participantById.get(participantId);
    return participant ? agentById.get(participant.agent_id) || null : null;
  };

  const decide = async (action: Action, approved: boolean) => {
    const owner = agentForParticipant(action.participant_id)?.party_id;
    if (!owner) {
      setError("The demo could not resolve this agent's human owner.");
      return;
    }
    setBusy(true);
    try {
      await api(`/v1/actions/${action.id}/decision`, {
        method: "POST",
        body: JSON.stringify({
          approved,
          decided_by_party_id: owner,
          note: approved ? "Approved in the Boop demo room" : "Declined in the Boop demo room",
        }),
      });
      const { deal, approvals, history } = await loadDeal(negotiation.id);
      setNegotiation((current) => ({ ...deal, demo: current?.demo }));
      setPending(approvals);
      setEvents(history);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Decision failed.");
    } finally {
      setBusy(false);
    }
  };

  if (negotiation && selectedProperty) {
    return (
      <DealRoom
        negotiation={negotiation}
        property={selectedProperty}
        pending={pending}
        events={events}
        busy={busy}
        agentForParticipant={agentForParticipant}
        onDecide={decide}
        onReset={() => {
          setNegotiation(null);
          setPending([]);
          setEvents([]);
          setError("");
        }}
        error={error}
      />
    );
  }

  return (
    <main className="app-shell">
      <Header stats={catalog?.stats} />
      <section className="hero-grid">
        <div className="hero-copy">
          <div className="eyebrow"><span /> Agent-powered real estate</div>
          <h1>Set the terms.<br />Let them <em>deal.</em></h1>
          <p className="hero-lede">
            Configure your negotiator, enter a live market, and approve every move before
            it becomes real.
          </p>
          <div className="trust-row">
            <div><strong>{catalog?.stats.buyers || 12}</strong><span>buyer agents ready</span></div>
            <div><strong>{catalog?.stats.sellers || 8}</strong><span>seller agents ready</span></div>
            <div><strong>100%</strong><span>human-approved</span></div>
          </div>
          <MarketStrip catalog={catalog} />
        </div>

        <form className="config-card" onSubmit={startDeal}>
          <div className="card-heading">
            <div><span className="step-count">01</span><h2>Build your agent</h2></div>
            <span className="secure-pill">Human in control</span>
          </div>

          <div className="role-toggle" aria-label="Choose your side">
            <button type="button" className={role === "buyer" ? "active" : ""} onClick={() => switchRole("buyer")}>
              I&apos;m buying
            </button>
            <button type="button" className={role === "seller" ? "active" : ""} onClick={() => switchRole("seller")}>
              I&apos;m selling
            </button>
          </div>

          <div className="field-grid two">
            <label>Your name<input value={humanName} onChange={(e) => setHumanName(e.target.value)} required /></label>
            <label>Agent name<input value={agentName} onChange={(e) => setAgentName(e.target.value)} required /></label>
          </div>

          <label className="wide-label">Property
            <select value={propertyId} onChange={(e) => selectProperty(e.target.value)} required>
              {catalog?.properties.map((property) => (
                <option key={property.id} value={property.id}>{property.address_line1} · {money(property.list_price)}</option>
              ))}
            </select>
          </label>

          <div className="temperament-grid">
            <RangeField label="Patience" value={patience} setValue={setPatience} low="Quick" high="Unhurried" color="coral" />
            <RangeField label="Aggressiveness" value={aggressiveness} setValue={setAggressiveness} low="Gentle" high="Hardball" color="ink" />
          </div>

          <div className="field-grid two compact-fields">
            <label>{role === "buyer" ? "Absolute ceiling" : "Absolute floor"}
              <span className="money-input"><span>$</span><input type="number" min="1" value={priceLimit} onChange={(e) => setPriceLimit(e.target.value)} required /></span>
            </label>
            <label>Competition
              <select value={competitors} onChange={(e) => setCompetitors(e.target.value)}>
                <option value="1">1 other buyer</option><option value="2">2 other buyers</option><option value="3">3 other buyers</option><option value="4">4 other buyers</option>
              </select>
            </label>
            <label>Financing
              <select value={financing} onChange={(e) => setFinancing(e.target.value)} disabled={role === "seller"}>
                <option value="conventional">Conventional</option><option value="cash">Cash</option><option value="jumbo">Jumbo</option><option value="FHA">FHA</option>
              </select>
            </label>
            <label>Closing pace
              <select value={closingDays} onChange={(e) => setClosingDays(e.target.value)}>
                <option value="14">14 days</option><option value="21">21 days</option><option value="30">30 days</option><option value="45">45 days</option><option value="60">60 days</option>
              </select>
            </label>
            <label>Contingencies
              <select value={contingencyPosture} onChange={(e) => setContingencyPosture(e.target.value)}>
                <option value="strict">Protective</option><option value="balanced">Balanced</option><option value="flexible">Flexible</option>
              </select>
            </label>
            <label>Earnest money
              <select value={earnestPct} onChange={(e) => setEarnestPct(e.target.value)}>
                <option value="1">1%</option><option value="2">2%</option><option value="3">3%</option><option value="5">5%</option>
              </select>
            </label>
          </div>

          {error && <p className="error-banner">{error}</p>}
          <button className="primary-cta" type="submit" disabled={busy || !catalog}>
            <span>{busy ? "Entering the market…" : "Find me a deal"}</span><b>↗</b>
          </button>
          <p className="approval-note"><span>✓</span> Nothing moves without your final approval.</p>
        </form>
      </section>
    </main>
  );
}

function Header({ stats }: { stats?: Catalog["stats"] }) {
  return <header className="topbar">
    <button className="brand" type="button" onClick={() => window.location.assign("/")} aria-label="Return to Boop home"><span className="brand-mark">b</span><strong>boop</strong></button>
    <div className="market-status"><span className="live-dot" /> MARKET ONLINE <b>{stats?.negotiations || 0} ROOMS</b></div>
    <div className="header-note">REAL ESTATE, NEGOTIATED DIFFERENTLY</div>
  </header>;
}

function RangeField({ label, value, setValue, low, high, color }: { label: string; value: number; setValue: (value: number) => void; low: string; high: string; color: string }) {
  const id = `range-${label.toLowerCase()}`;
  return <div className="range-field">
    <span className="range-title"><label htmlFor={id}>{label}</label><strong>{value}</strong></span>
    <input id={id} aria-valuetext={`${value} out of 100`} className={color} type="range" min="0" max="100" value={value} onChange={(e) => setValue(Number(e.target.value))} style={{ "--range": `${value}%` } as React.CSSProperties} />
    <span className="range-poles"><small>{low}</small><small>{high}</small></span>
  </div>;
}

function MarketStrip({ catalog }: { catalog: Catalog | null }) {
  const properties = catalog?.properties.slice(0, 3) || [];
  return <div className="market-strip">
    <div className="strip-title"><span>LIVE INVENTORY</span><b>{catalog?.stats.properties || "—"} homes</b></div>
    {properties.map((property, index) => <div className="mini-property" key={property.id}>
      <span className={`property-swatch swatch-${index + 1}`}>{property.region}</span>
      <div><strong>{property.address_line1}</strong><small>{property.city} · {property.bedrooms} bd · {money(property.list_price)}</small></div>
    </div>)}
  </div>;
}

function DealRoom({ negotiation, property, pending, events, busy, agentForParticipant, onDecide, onReset, error }: {
  negotiation: Negotiation;
  property: Property;
  pending: Action[];
  events: Event[];
  busy: boolean;
  agentForParticipant: (id: string | null) => Agent | null;
  onDecide: (action: Action, approved: boolean) => void;
  onReset: () => void;
  error: string;
}) {
  const accepted = negotiation.offers.find((offer) => offer.status === "accepted");
  return <main className="deal-shell">
    <Header />
    <section className="deal-hero">
      <button className="back-button" onClick={onReset}>← New agent</button>
      <div className="deal-address"><span className="eyebrow"><span /> LIVE NEGOTIATION</span><h1>{property.address_line1}</h1><p>{property.city}, {property.region} · {property.bedrooms} bed · {property.bathrooms} bath · {property.interior_sqft?.toLocaleString()} ft²</p></div>
      <div className={`deal-state ${negotiation.status}`}><span>{negotiation.status === "agreement_reached" ? "Deal found" : "Agents working"}</span><strong>{accepted ? money(accepted.amount) : `${negotiation.round_number} rounds`}</strong></div>
    </section>
    <section className="deal-grid">
      <aside className="participants-panel panel">
        <div className="panel-title"><span>THE ROOM</span><b>{negotiation.participants.length} agents</b></div>
        <div className="participant-list">
          {negotiation.participants.map((participant) => {
            const agent = agentForParticipant(participant.id);
            return <div className="participant" key={participant.id}>
              <div className={`avatar ${participant.side}`}>{agent?.name?.charAt(0) || "A"}</div>
              <div><strong>{agent?.name || "Configured agent"}{participant.is_primary && <i>YOURS</i>}</strong><span>{participant.side} · {agent?.owner?.name || "Demo principal"}</span></div>
              <span className="agent-live" />
            </div>;
          })}
        </div>
        <div className="property-brief">
          <span>LIST PRICE</span><strong>{money(property.list_price)}</strong><p>{property.description}</p>
          <div className="feature-chips">{property.features.slice(0, 4).map((feature) => <small key={feature}>{feature}</small>)}</div>
        </div>
      </aside>

      <section className="timeline-panel panel">
        <div className="panel-title"><span>DEAL TAPE</span><b>Live</b></div>
        <div className="timeline">
          {events.length === 0 && <div className="thinking-state"><span className="thinking-orbit" /><strong>Agents are reading the room</strong><p>First offers usually arrive in a moment.</p></div>}
          {events.filter((event) => ["offer.made", "offer.countered", "offer.accepted", "offer.rejected", "message.asked", "message.answered", "negotiation.started"].includes(event.event_type)).map((event) => {
            const agent = agentForParticipant(event.participant_id);
            return <article className={`event-row ${event.event_type}`} key={event.id}>
              <div className="event-pin">{event.event_type.startsWith("offer") ? "$" : "·"}</div>
              <div className="event-body"><span>{shortTime(event.created_at)} · {agent?.name || "Boop"}</span><strong>{labelize(event.event_type)}</strong>{event.payload.amount && <b>{money(event.payload.amount)}</b>}</div>
            </article>;
          })}
        </div>
      </section>

      <aside className="approval-panel panel">
        <div className="panel-title"><span>YOUR DESK</span><b>{pending.length} waiting</b></div>
        {error && <p className="error-banner">{error}</p>}
        {negotiation.status === "agreement_reached" ? <div className="agreement-card"><span>✓</span><h2>Terms agreed.</h2><strong>{money(accepted?.amount || 0)}</strong><p>Both sides approved the final move. The complete audit trail is saved.</p><button onClick={onReset}>Start another deal</button></div> : pending.length === 0 ? <div className="waiting-card"><span className="pulse-ring" /><h3>Monitoring the room</h3><p>New agent moves will land here for your approval.</p></div> : <div className="approval-stack">
          {pending.map((action) => {
            const agent = agentForParticipant(action.participant_id);
            return <article className="approval-card" key={action.id}>
              <div className="approval-agent"><div className={`avatar ${agent?.role || "buyer"}`}>{agent?.name?.charAt(0)}</div><div><strong>{agent?.name}</strong><span>proposes to {labelize(action.kind).toLowerCase()}</span></div></div>
              {action.payload.amount && <div className="proposed-price"><span>PROPOSED PRICE</span><strong>{money(action.payload.amount as string)}</strong></div>}
              {action.payload.financing && <div className="term-line"><span>{labelize(String(action.payload.financing))}</span><span>{action.payload.closing_date ? `Close ${action.payload.closing_date}` : ""}</span></div>}
              <p>{action.rationale}</p>
              <div className="decision-buttons"><button disabled={busy} onClick={() => onDecide(action, false)}>Decline</button><button disabled={busy} onClick={() => onDecide(action, true)}>Approve move <b>→</b></button></div>
            </article>;
          })}
        </div>}
      </aside>
    </section>
  </main>;
}
