# Methods overview

The analysis separates three dimensions of railway risk. PLP measures the replacement cost of directly damaged railway tracks, stations and structures. SLP measures the monetary value of scheduled passenger service capacity that cannot be accommodated after disrupted services are rerouted through the residual network. ILP measures passenger time-cost losses caused by delayed or cancelled passenger services.

The service-flow model uses a layered representation of the railway system. Infrastructure segments are reconstructed from OSM/OpenRailwayMap geometry. Scheduled passenger services from 12306 are decomposed into station-to-station train legs and assigned to feasible infrastructure paths. For each disrupted segment or city stress test, affected train legs are either rerouted through feasible operational paths or cancelled because of topological disconnection, excessive travel-time penalty, or residual-capacity constraints.

Hazard-conditioned losses are computed separately for river flooding, coastal flooding and landslides. The three hazards are interpreted as independent single-hazard lenses rather than a joint multi-hazard probability. This distinction is important for Fig. 4 and Fig. 5, where hazard dominance describes which single hazard contributes the largest conditional loss in each city.
