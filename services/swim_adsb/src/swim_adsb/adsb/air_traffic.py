"""
Copyright 2019 EUROCONTROL
==========================================

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following
   disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
   disclaimer in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products
   derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE
USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

==========================================

Editorial note: this license is an instance of the BSD license template as provided by the Open Source Initiative:
http://opensource.org/licenses/BSD-3-Clause

Details on EUROCONTROL: http://www.eurocontrol.int
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Tuple, List, Callable, Dict, Optional, Union, Any

from cachetools import cached, TTLCache
from opensky_network_client.models import FlightConnection, StateVector
from opensky_network_client.opensky_network import OpenskyNetworkClient
from proton import Message

from swim_adsb.adsb.opensky_auth import BearerAuth, TokenManager

__author__ = "EUROCONTROL (SWIM)"

_logger = logging.getLogger(__name__)

AirTrafficDataType = Dict[str, Union[str, float, int]]

MODE_ANONYMOUS = 'anonymous'
MODE_AUTHENTICATED = 'authenticated'

DEFAULT_STATES_TTL_IN_SEC = 1200
UNKNOWN_AIRPORT = "Unknown airport"


def _in_bbox(latitude: float, longitude: float, bbox: Dict[str, float]) -> bool:
    """
    Returns whether the given WGS84 coordinates fall inside the bounding box, expressed as a dict with
    keys ``lamin``, ``lamax``, ``lomin``, ``lomax``.
    """
    return bbox['lamin'] <= latitude <= bbox['lamax'] and bbox['lomin'] <= longitude <= bbox['lomax']


class AirTraffic:
    def __init__(self, opensky_config: Dict[str, Any]):
        """
        Using the OpenSky Network API it tracks the flights from and to specific airports.

        Supports two modes, selected via ``opensky_config['OPENSKY']['MODE']``:

        - ``anonymous`` (default): uses only the ``/states/all`` endpoint, which is available without
          credentials. Arrivals/departures are approximated from the vertical rate of the aircraft
          currently inside each airport's bounding box. No OpenSky account is required, which keeps the
          setup free of licensing concerns.
        - ``authenticated``: uses the historical ``/flights/arrival`` and ``/flights/departure``
          endpoints (real arrivals/departures), which since 2026-03-18 require OAuth2
          client-credentials authentication.

        :param opensky_config: the ``ADSB`` configuration block (contains ``TRAFFIC_TIMESPAN_IN_DAYS``,
                               ``CITIES``, ``CITIES_BBOX`` and the ``OPENSKY`` sub-block)
        """
        self.traffic_time_span_in_days = opensky_config['TRAFFIC_TIMESPAN_IN_DAYS']

        opensky = opensky_config.get('OPENSKY', {})
        self.mode = (opensky.get('MODE') or MODE_ANONYMOUS).strip().lower()

        # Map airport ICAO -> bounding box. The config keys bounding boxes by (readable) city name,
        # while the topic handlers receive the airport ICAO code, so we translate here.
        cities_bbox = opensky_config.get('CITIES_BBOX', {})
        cities = opensky_config.get('CITIES', {})
        self._bbox_by_icao = {
            code: cities_bbox[city]
            for city, code in cities.items()
            if city in cities_bbox
        }

        self.client = OpenskyNetworkClient.create('opensky-network.org', timeout=30)

        # The pinned opensky-network-client hardcodes endpoint paths with a trailing slash
        # (e.g. 'api/states/all/'), which the OpenSky API now answers with 404. Strip the trailing
        # slash on the client instance so both modes work, without forking the dependency.
        for _url_attr in ('_url_states', '_url_flights_arrival', '_url_flights_departure'):
            setattr(self.client, _url_attr, getattr(self.client, _url_attr).rstrip('/'))

        if self.mode == MODE_AUTHENTICATED:
            token_manager = TokenManager(
                token_url=opensky['TOKEN_URL'],
                client_id=opensky['CLIENT_ID'],
                client_secret=opensky['CLIENT_SECRET'],
            )
            # Inject the OAuth2 bearer token into the pinned client's underlying requests.Session
            # without forking the dependency. `.auth` must be set AFTER the client is constructed,
            # because rest_client's RequestHandler.__init__ overwrites `.auth` on the session.
            self.client._request_handler._request_handler.auth = BearerAuth(token_manager)
            _logger.info("OpenSky client configured in AUTHENTICATED mode (real arrivals/departures)")
        else:
            _logger.info("OpenSky client configured in ANONYMOUS mode (states-only heuristic)")

        # Cached all-states fetch used by the anonymous mode. The TTL is long by default to stay under
        # OpenSky's ~400 credits/day anonymous cap (one /states/all call costs up to 4 credits).
        states_ttl = opensky.get('STATES_TTL_IN_SEC', DEFAULT_STATES_TTL_IN_SEC)
        self._all_states_cached = cached(cache=TTLCache(maxsize=1, ttl=states_ttl))(self._fetch_all_states)

    ##################
    # ANONYMOUS MODE
    ##################

    def _fetch_all_states(self) -> List[StateVector]:
        """
        Returns the current list of aircraft states from ``/states/all`` (all aircraft). Errors are
        logged and turned into an empty list so a transient OpenSky failure does not crash publishing.
        """
        try:
            states = self.client.get_states()
            return states.states or []
        except Exception as e:
            _logger.error("Failed to fetch states from OpenSky: %s", str(e))
            return []

    def _states_only_handler(self, airport: str, climbing: bool) -> List[AirTrafficDataType]:
        """
        Approximates arrivals/departures for an airport using only the live state vectors: aircraft
        inside the airport's bounding box are classified by their vertical rate (climbing => departing,
        otherwise => arriving).

        :param airport: airport ICAO code
        :param climbing: True to select climbing aircraft (departures), False for the rest (arrivals)
        """
        bbox = self._bbox_by_icao.get(airport)
        states = self._all_states_cached()

        data = []
        for state in states:
            if state.latitude is None or state.longitude is None:
                continue

            if bbox is not None and not _in_bbox(state.latitude, state.longitude, bbox):
                continue

            vertical_rate = state.vertical_rate_in_m_per_sec or 0.0
            is_climbing = vertical_rate > 0

            if climbing != is_climbing:
                continue

            data.append(self._state_to_flight_data(state, airport, climbing))

        return data

    @staticmethod
    def _state_to_flight_data(state: StateVector, airport: str, climbing: bool) -> AirTrafficDataType:
        """
        Maps a live state vector to the frontend flight-data shape. In anonymous mode the real
        origin/destination is unknown, so only the side implied by the airport is filled in.
        """
        return {
            'icao24': state.icao24,
            'lat': state.latitude,
            'lng': state.longitude,
            'from': airport if climbing else UNKNOWN_AIRPORT,
            'to': UNKNOWN_AIRPORT if climbing else airport,
            'last_contact': state.last_contact_in_sec
        }

    ######################
    # AUTHENTICATED MODE
    ######################

    @property
    def _days_span_in_timestamps(self) -> Tuple[int, int]:
        """

        Returns the timestamp of the start (00:00:00 AM) of the day `traffic_time_span_in_days`
        before the current one and the timestamp of the end (23:59:59 PM) of the current day.

        Timestamps are in seconds since UNIX epoch.

        :return:
        """
        last_day = datetime.today()
        first_day = last_day - timedelta(days=self.traffic_time_span_in_days)

        start_of_first_day = first_day.replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_last_day = last_day.replace(hour=23, minute=59, second=59, microsecond=999999)

        return int(start_of_first_day .timestamp()), int(end_of_last_day.timestamp())

    def _flight_connections_today(self, icao: str, callback: Callable) -> List[FlightConnection]:
        """
        Returns the flight connections (arrivals or departures based on the callback) of the current
        day.

        :param icao: airport identifier
        """
        begin, end = self._days_span_in_timestamps

        try:
            result = callback(icao, begin, end)
        except Exception as e:
            _logger.error(str(e))
            result = []

        return result

    @cached(cache=TTLCache(maxsize=1024, ttl=600))
    def _arrivals_today_handler(self, icao: str) -> List[FlightConnection]:
        """
        Returns the flight arrivals of the current day.

        The result is cached for 10 minutes (could be more) as the flight arrivals do not change so
        often within a day

        :param icao: airport identifier
        """
        return self._flight_connections_today(icao, callback=self.client.get_flight_arrivals)

    @cached(cache=TTLCache(maxsize=1024, ttl=600))
    def _departures_today_handler(self, icao: str) -> List[FlightConnection]:
        """
        Returns the flight departures of the current day.

        The result is cached for 10 minutes (could be more) as the flight departures do not change
        so often within a day

        :param icao: airport identifier
        """
        return self._flight_connections_today(icao, callback=self.client.get_flight_departures)

    def _get_states(self) -> List[StateVector]:
        """
        Returns the current list of flight states
        """
        try:
            states = self.client.get_states()
            result = states.states
        except Exception as e:
            _logger.error(str(e))
            result = []

        return result

    @cached(cache=TTLCache(maxsize=1024, ttl=60))
    def get_states_dict(self, context: Optional[Any] = None) -> Dict[str, StateVector]:
        """
        """
        states = self._get_states()

        return {state.icao24: state for state in states}

    def _flight_connection_handler(
            self,
            airport: str,
            states_dict: Dict[str, StateVector],
            get_flight_connections_handler: Callable) -> List[AirTrafficDataType]:
        """
        Matches the flight connections (arrivals or departures of the airport depending on the
        provided handler) with the current states (flights on going) and returns a subset of the
        data of those flights.
        :param airport: icao of the airport
        :param states_dict:
        :param get_flight_connections_handler:
        :return:
        """
        flight_connections = get_flight_connections_handler(airport)

        flight_connections_dict = {fc.icao24: fc for fc in flight_connections if fc.icao24}

        flight_connections_with_state = {
            icao24: fc
            for icao24, fc in flight_connections_dict.items()
            if icao24 in states_dict
        }

        data = [self._get_flight_data(states_dict.get(fc_icao24), fc)
                for fc_icao24, fc in flight_connections_with_state.items()]

        return data

    @staticmethod
    def _get_flight_data(state: StateVector, flight_connection: FlightConnection) \
            -> AirTrafficDataType:
        """
        Combines data of an ongoing flight and an arrival or departure and returns a subset of it.
        :param state:
        :param flight_connection:
        :return:
        """
        from_airport = flight_connection.est_departure_airport or "Unknown airport"
        to_airport = flight_connection.est_arrival_airport or "Unknown airport"

        return {
            'icao24': state.icao24,
            'lat': state.latitude,
            'lng': state.longitude,
            'from': from_airport,
            'to': to_airport,
            'last_contact': state.last_contact_in_sec
        }

    ############
    # HANDLERS
    ############

    def arrivals_handler(self, airport: str, context: Optional[Any] = None) -> Message:
        """
        Is the callback that will be used to the arrival related topics
        """
        if self.mode == MODE_AUTHENTICATED:
            data = self._flight_connection_handler(
                airport,
                states_dict=self.get_states_dict(),
                get_flight_connections_handler=self._arrivals_today_handler
            )
        else:
            data = self._states_only_handler(airport, climbing=False)

        return Message(body=json.dumps(data), content_type='application/json')

    def departures_handler(self, airport: str, context: Optional[Any] = None) -> Message:
        """
        Is the callback that will be used to the departure related topics
        """
        if self.mode == MODE_AUTHENTICATED:
            data = self._flight_connection_handler(
                airport,
                states_dict=self.get_states_dict(),
                get_flight_connections_handler=self._departures_today_handler
            )
        else:
            data = self._states_only_handler(airport, climbing=True)

        return Message(body=json.dumps(data), content_type='application/json')
