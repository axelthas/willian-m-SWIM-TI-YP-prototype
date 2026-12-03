# SWIM-TI Yellow Profile Prototype

## Overview
This document describes the procedure to get up and running a SWIM-TI demo platform which enables external client systems to 
get real time air traffic information. The real time air traffic is retrieved from [OpenSky Network](https://opensky-network.org)
based on arrivals and departures of pre-configured airports. Based on the SWIM-TI specifications, this demo utilises the AMQP v1.0 
protocol in order to enable a `producer` to publish real time air traffic data per topic (arrivals or departures of specific airports)
and a `consumer` to subscribe to one or more such topics and receive the relevant information.


More specifically, the main services involved are:

- **Subscription Manager**: is the core of the whole system wrapping up the broker where the data flows through by managing its topics 
to be published and its queues to consume from. It is supposed to be broker agnostic and for this demo [RabbitMQ](https://www.rabbitmq.com/)
is used as a broker. Moreover it stores topics' and subscriptions' metadata in a [PostgreSQL](https://www.postgresql.org/)
database and it exposes a REST API based on the [OpenAPI](https://www.openapis.org/) specifications.
- **SWIM ADSB** is the `producer` implementation which publishes real time air traffic data of arrivals and departures to specific airports.
- **SWIM Explorer** is the `consumer` implementation which subscribes to arrival or departure topics and displays the air traffic in real time
on a map.

> Both SWIM ADSB and SWIM Explorer make use of the [pubsub-facades](https://github.com/eurocontrol-swim/pubsub-facades)
library which allows them to speak to the Subscription Manager as well as the broker.

The platform is designed with a microservices approach and is run with [docker](https://docker.com).

Below you can see the architecture design diagram along with the relationships of the COTS as well as the internally developed
services and libraries:

![alt text](swim.png "SWIM architecture")


## Installation

### Step by step
The steps bellow will allow you to build and run the SWIM-TI demo from scratch. Make sure you follow them one by one in the given order.

#### Prerequisites
Before starting, make sure the following software is installed and working on your machine:
    
Use Docker Engine with Docker Compose v2 or later, Git, and Python 3. On Windows,
use Docker Desktop with Linux containers. Old Docker Toolbox VM port forwarding
is not supported by these localhost-only defaults.

In a DevHarbour devcontainer, use Docker-outside-of-Docker and run `./swim.sh`
from the repository. The launcher uses the host Docker daemon and resolves the
workspace bind mount to its path on that host. Use `./swim.sh compose` instead
of calling `docker compose` directly in the devcontainer. For a custom mount
layout, export `SWIM_HOST_WORKSPACE` with the absolute repository path on the
Docker host. On the host itself, the launcher uses the local checkout by default.

#### Download repositories

> **NOTE**: The next steps are done on a Unix-like command line interface (CLI) for all users. Linux and Mac users can
> use any terminal application, however the Windows users will have to use the Docker CLI client that comes with Docker
> Toolbox on Windows. This can be accessed by starting **Docker Quickstart Terminal**.

First we need to clone this repository:

```shell
git clone https://github.com/eurocontrol-swim/SWIM-TI-YP-prototype.git
cd SWIM-TI-YP-prototype
```

#### Configuration
Then we have to provide the necessary configuration of the services. This involves:

- setting up the required users
- application specific configuration

##### SWIM users
Several users are required across the SWIM platform such as db users, broker users etc.
You can use the following command in order to generate them automatically:
```shell
. ./swim.sh user_config
```

> the leading `.` before `./swim.sh user_config` is required in order the provided usernames and passwords to be exported 
> as environment variables on the host machine

The output will look like:

```shell
SWIM user configuration...
==========================

Database user
[OK]
Subscription Manager admin user
[OK]

SWIM ADSB user for Subscription Manager
[OK]

SWIM Explorer user for Subscription Manager
[OK]

Broker admin user
[OK]

Broker Management user
[OK]

SWIM Explorer user for the broker
[OK]
```


However, you can always choose your own usernames/passwords by using the prompt option of the command:
```shell
. ./swim.sh user_config --prompt
```

> Passwords can take any character and need to be 10 or more characters long. Each provided password will be
checked for robustness and if it is deemed that it is not robust enough you will be re-prompted to choose a different one.

The interaction will look like:

```shell
SWIM user configuration...
==========================

Database user
 username: swim 
 password: 
[OK]

Subscription Manager admin user
 username: sm-admin 
 password: 
[OK]

SWIM ADSB user for Subscription Manager
 username: swim-adsb 
 password: 
The password is not strong enough. Please try again:
 password: 
[OK]

SWIM Explorer user for Subscription Manager
 username: swim-explorer 
 password: 
[OK]

Broker admin user
 username: swim-broker-admin 
 password: 
[OK]

Broker Management user
 username: swim-broker-mgmt 
 password: 
[OK]

SWIM Explorer user for the broker
 username: swim-explorer-broker 
 password: 
[OK]
```


You can verify that the provided usernames and passwords were exported as environment variables by issuing the following
command:

```shell
env
```

##### Application config files
Under the services folder you can find one folder per app containing a `config.yml` file. These are already configured but 
you may want to update the airports involved in the SWIM ADSB application. The config entry looks as following and you can 
add a new airport by choosing a name and assigning to it the corresponding ICAO code (more info [here](http://airportsbase.org/)).

The `INTERVAL_IN_SEC` variable defines the refresh rate of the air traffic data in seconds. The chosen value depends on the 
number of airports to retrieve information from as well as your internet speed:

```yaml

ADSB:
  CITIES:
    Brussels: 'EBBR'
    Amsterdam: 'EHAM'
    Paris: 'LFPG'
    Berlin: 'EDDB'
    Athens: 'LGAV'
    Heathrow: 'EGLL'
    <my city>: 'icao code' 
  INTERVAL_IN_SEC: 5
```

### Deployment
For the deployment process you can use the provided `shell` script `swim.sh`. Before using it though make it
executable with the following command:

```shell
chmod +x swim.sh
```

Moreover you can see the available options of this script with:
```shell
./swim.sh help
Usage: swim.sh [COMMAND] [OPTIONS]

Commands:
    user_config             Generates username/password for all the SWIM related users
    user_config --prompt    Prompts for username/password for all the SWIM related users
    build                   Builds the SWIM images without removing project data
    provision               Provisions the Subscription Manager with initial data (users)
    start                   Starts up all the SWIM services
    stop                    Stops all the services
    stop --clean            Stops all the services and cleans up the containers
    stop --purge            Stops all the services and cleans up the containers and volumes
    status                  Displays the status of the SWIM containers
    compose [ARGS...]       Runs Docker Compose for this SWIM project
```

In order to get the demo platform up and running we first need to download the necessary repositories and build the 
involved docker images with the following command:
 
```shell
./swim.sh build
```

> The first time you run this command it will take some time because of the download/build of docker images.
> this has to be run only the first time we start SWIM


After the necessary images are built we are ready to get the services up and running. Before that
we'll need to provision the Subscription Manager and the broker with some initial data about the involved users and this 
can be done with:
 
```shell
./swim.sh provision
```
> this has to be run only the first time we start SWIM

and then we can start the services:

```shell
./swim.sh start
```

In order to make sure that all services (docker containers) are running you can run:
```shell
./swim.sh status
```

Compose creates a dedicated bridge for this checkout and uses project-scoped
container names. Service-to-service connections use the bridge and do not need
published ports. PostgreSQL is not published. The bridge permits outbound OpenSky
connections. Open the following endpoints on the Docker host, not inside the
devcontainer:

| Service | Local endpoint | Host port override in `.env` |
| --- | --- | --- |
| SWIM Explorer | `http://localhost:13000` | `SWIM_EXPLORER_PORT` |
| Subscription Manager | `https://localhost:18443` | `SWIM_HTTPS_PORT` |
| RabbitMQ Management | `https://localhost:15671` | `SWIM_RABBITMQ_MANAGEMENT_PORT` |
| RabbitMQ AMQPS | `amqps://localhost:25671` | `SWIM_AMQPS_PORT` |

All four ports bind to IPv4 loopback (`127.0.0.1`). The Nginx HTTP redirect is
not published. DevHarbour does not need another port forward for these URLs on
the Docker host. If a host port is in use, set its override in `.env` and run
`./swim.sh start` again. Keep the same Compose project name to reuse the existing
PostgreSQL and RabbitMQ volumes.

### Optional: tailnet HTTPS with DevHarbour

Keep the base stack running. Start the optional browser proxies:

```bash
./swim.sh compose -f docker-compose.yml -f compose.devharbour.yml up -d --no-deps --no-build devharbour-web devharbour-rabbitmq
```

Open each service from an authenticated DevHarbour session on the tailnet.
With Tailscale Serve enabled, DevHarbour allocates an HTTPS URL when you open
an eligible port. Use Serve, not Funnel.

| App | DevHarbour service | Container port | Host HTTP port | Host port override |
| --- | --- | --- | --- | --- |
| SWIM Explorer | `devharbour-web` | `8000` | `18000` | `SWIM_DEVHARBOUR_EXPLORER_PORT` |
| Subscription Manager | `devharbour-web` | `8080` | `18080` | `SWIM_DEVHARBOUR_SUBSCRIPTION_PORT` |
| RabbitMQ Management | `devharbour-rabbitmq` | `9001` | `19001` | `SWIM_DEVHARBOUR_RABBITMQ_PORT` |

To embed Subscription Manager, set `SWIM_DEVHARBOUR_FRAME_ORIGIN` in `.env` to
the exact HTTPS origin of your DevHarbour dashboard (no path or trailing slash).
Re-create `devharbour-web` with the command above after setting it. With no
origin set, only Subscription Manager's own origin can embed it.

The host HTTP ports bind only to `127.0.0.1`. The RabbitMQ proxy verifies TLS
against the broker CA and does not change RabbitMQ users or passwords. Do not
share broker access with untrusted operators if default credentials are enabled.
The original endpoints, internal SWIM TLS, and RabbitMQ AMQPS are unchanged.

To stop only the optional browser proxies:

```bash
./swim.sh compose -f docker-compose.yml -f compose.devharbour.yml stop devharbour-web devharbour-rabbitmq
```

### Usage

#### SWIM Explorer
As soon as the platform is up and running, you can point your browser to [http://localhost:13000](http://localhost:13000) in
order to access SWIM Explorer and play around. You can subscribe, pause, resume or unsubscribe from topics like
`arrivals.brussels` and see the real time position of the involved airplanes on the map. Explorer uses public
[OpenStreetMap tiles](https://operations.osmfoundation.org/policies/tiles/) for light interactive use. No tile API key is needed. The interface will look similar
to the below image:


> NOTE: SWIM Explorer is supposed to be a client application, .i.e out of the scope of SWIM-TI platform. However, for
> the purpose of this demo it comes together with the rest of the services, but it runs as a standalone web application
> not passing through the web server.

![alt text](explorer.jpg "SWIM Explorer")

##### Aircraft data source (OpenSky Network)

`swim_adsb` sources aircraft data from the [OpenSky Network](https://opensky-network.org/). Since
OpenSky removed anonymous access to the historical flights endpoints (and moved to OAuth2), the
service supports two modes, selected with the `OPENSKY_MODE` environment variable:

- **`anonymous`** (default) — uses only the public `/states/all` endpoint, so **no OpenSky account or
  credentials are required**. Arrivals/departures are approximated from each aircraft's vertical rate
  within an airport's bounding box (climbing → departures, otherwise → arrivals). Ideal when you only
  need message flow (e.g. testing a client/gateway) and want to avoid any data-licensing concerns.
  OpenSky's anonymous quota is small (~400 credits/day), so `ADSB.OPENSKY.STATES_TTL_IN_SEC` in
  `services/swim_adsb/config.yml` defaults to 1200 s (states are cached and shared across topics).

- **`authenticated`** — uses the real `/flights/arrival` and `/flights/departure` endpoints. Create a
  free (non-commercial) OpenSky account, generate an API client, then export the credentials before
  starting the platform:

  ```shell
  export OPENSKY_MODE=authenticated
  export OPENSKY_CLIENT_ID=<your client id>
  export OPENSKY_CLIENT_SECRET=<your client secret>
  ./swim.sh start
  ```

  > Note: the OpenSky free tier is for non-commercial use. For commercial use contact OpenSky for a
  > license.

#### SWIM Subscription Manager
Additionally, you may access the SWIM Subscription Manager OpenAPI specs site using the following link:
[https://localhost:18443/subscription-manager/api/1.0/ui/#/](https://localhost:18443/subscription-manager/api/1.0/ui/#/). Notice
that you may get a warning saying the the connections if not safe. This is expected as this demo uses mock certificates
and not real ones. In there you can interact with it by observing the various transactions of topics and subscriptions
that happen while using SWIM Explorer. You can login using the user and password you provided during the user
configuration step earlier. The interface will look like the following image:

![alt text](subscription-manager.jpg "Subscription Manager")

#### RabbitMQ Management
Lastly, you can also access the RabbitMQ management page using the following link:
[https://localhost:15671/#/](https://localhost:15671/#/). Notice that you may get a warning saying the the connections 
if not safe. This is expected as this demo uses mock certificates and not real ones. In there you can observe the queues
that are created/deleted while using SWIM Explorer as well as statistics about the flow of the incoming messages. You
can login using the user and password you provided during the user configuration step earlier. The interface will look
similar to the following image:

![alt text](broker.jpg "RabbitMQ Management")

### Stopping the Platform


In order to tear the platform down you can do:

```shell
./swim.sh stop
```

If you also want to remove completely the involved docker containers you can do:
```shell
./swim.sh stop --clean
```

and if you want to remove the involved docker containers and volumes as well you can do:
```shell
./swim.sh stop --purge
```


In case there is a change on the involved repositories you can update them by calling:
```shell
./swim.sh stop --clean  # if SWIM is up running
./swim.sh build
```
