# DB1B and DB1C: what the data is

DB1B is the US DOT / BTS **Airline Origin and Destination Survey**. It is a sample of domestic
airline tickets, published quarterly as three related tables. The coupon table is the one this
project calls **DB1C** (the file name on BTS is `DB1BCoupon`); the other two are `DB1BMarket`
and `DB1BTicket`. All three join on `ItinID` (the itinerary), and market rows also carry `MktID`.

Source: Bureau of Transportation Statistics, *Airline Origin and Destination Survey (DB1B)*,
<https://www.transtats.bts.gov/Tables.asp?QO_VQ=EFI> (field definitions on the same page).
Files are downloaded from `https://transtats.bts.gov/PREZIP/`. The data is free and needs no
login. The field lists below follow the BTS table dictionaries; check them against the BTS page
when a new vintage is pinned.

## Sampling

DB1B is a **10% sample of airline tickets**. Reporting carriers submit every ticket whose
ticket number ends in zero, so the sample is drawn by ticket number, not at random per
itinerary, and covers all itineraries on the sampled tickets. Passenger counts in the tables are
therefore counts within the sample: scale by 10 to estimate totals. Only domestic itineraries
that include a US reporting carrier are kept for this project (see `CLAUDE.md`).

## Tables

### DB1BCoupon (DB1C): one row per flight coupon

`ItinID`, `MktID`, `SeqNum`, `Coupons`, `Year`, `Quarter`, `Origin`, `OriginAirportID`,
`OriginAirportSeqID`, `OriginCityMarketID`, `OriginCountry`, `OriginStateFips`, `OriginState`,
`OriginStateName`, `OriginWac`, `Dest`, `DestAirportID`, `DestAirportSeqID`,
`DestCityMarketID`, `DestCountry`, `DestStateFips`, `DestState`, `DestStateName`, `DestWac`,
`Break`, `CouponType`, `TkCarrier`, `OpCarrier`, `RPCarrier`, `Passengers`, `FareClass`,
`Distance`, `DistanceGroup`, `Gateway`, `ItinGeoType`, `CouponGeoType`.

### DB1BMarket: one row per directional airport-pair market of an itinerary

`ItinID`, `MktID`, `MktCoupons`, `Year`, `Quarter`, `Origin`, `OriginAirportID`,
`OriginAirportSeqID`, `OriginCityMarketID`, `OriginCountry`, `OriginStateFips`, `OriginState`,
`OriginStateName`, `OriginWac`, `Dest`, `DestAirportID`, `DestAirportSeqID`,
`DestCityMarketID`, `DestCountry`, `DestStateFips`, `DestState`, `DestStateName`, `DestWac`,
`AirportGroup`, `WacGroup`, `TkCarrierChange`, `TkCarrierGroup`, `OpCarrierChange`,
`OpCarrierGroup`, `RPCarrier`, `TkCarrier`, `OpCarrier`, `BulkFare`, `Passengers`, `MktFare`,
`MktDistance`, `MktDistanceGroup`, `MktMilesFlown`, `NonStopMiles`, `ItinGeoType`,
`MktGeoType`.

### DB1BTicket: one row per itinerary

`ItinID`, `Coupons`, `Year`, `Quarter`, `Origin`, `OriginAirportID`, `OriginAirportSeqID`,
`OriginCityMarketID`, `OriginCountry`, `OriginStateFips`, `OriginState`, `OriginStateName`,
`OriginWac`, `RoundTrip`, `OnLine`, `DollarCred`, `FarePerMile`, `RPCarrier`, `Passengers`,
`ItinFare`, `BulkFare`, `Distance`, `DistanceGroup`, `MilesFlown`, `ItinGeoType`.

## How this repo fetches it

`python -m aero_vector.fetch_db1b` downloads one year (four quarters of each table) from the
URLs pinned in `data/db1b_pins.json` into `data/raw/` (git-ignored) and verifies each file's
SHA-256. The pins file records the year and the vintage. See the module docstring for the
`--pin` step that records checksums.
