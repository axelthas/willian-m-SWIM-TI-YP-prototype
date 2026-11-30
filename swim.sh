#!/bin/bash
# Build, provision, and manage the local SWIM Compose project.

ROOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
SERVICES_DIR=${ROOT_DIR}'/services'
UTILS_DIR=${ROOT_DIR}'/utils'
DOS2UNIX="${UTILS_DIR}/dos2unix.exe"
BASE_DIR=${SERVICES_DIR}'/base'
SUBSCRIPTION_MANAGER_DIR=${SERVICES_DIR}"/subscription_manager"
SUBSCRIPTION_MANAGER_DIR_SRC=${SUBSCRIPTION_MANAGER_DIR}"/src"
SWIM_ADSB_DIR=${SERVICES_DIR}"/swim_adsb"
SWIM_ADSB_DIR_SRC=${SWIM_ADSB_DIR}"/src"
SWIM_EXPLORER_DIR=${SERVICES_DIR}"/swim_explorer"
SWIM_EXPLORER_DIR_SRC=${SWIM_EXPLORER_DIR}"/src"
SWIM_USER_CONFIG_DIR=${SERVICES_DIR}"/swim_user_config"
SWIM_USER_CONFIG_DIR_SRC=${SWIM_USER_CONFIG_DIR}"/src"

# Run Compose from the project directory and translate devcontainer bind mounts.
compose() (
  cd "$ROOT_DIR" || exit 1
  if [[ -z ${SWIM_HOST_WORKSPACE:-} && -f /.dockerenv ]]; then
    SWIM_HOST_WORKSPACE=$(host_workspace) || exit 1
    if [[ -z $SWIM_HOST_WORKSPACE ]]; then
      echo 'Cannot map the devcontainer workspace to the Docker host. Set SWIM_HOST_WORKSPACE to the absolute path on the Docker host.' >&2
      exit 1
    fi
    export SWIM_HOST_WORKSPACE
  fi
  docker compose "$@"
)

# Find the exact repository mount in the current devcontainer's Docker metadata.
host_workspace() {
  local mounts source destination
  mounts=$(docker inspect --type container "$(hostname)" \
    --format '{{range .Mounts}}{{if eq .Type "bind"}}{{printf "%s\t%s\n" .Source .Destination}}{{end}}{{end}}') || return 1
  while IFS=$'\t' read -r source destination; do
    if [[ $destination == "$ROOT_DIR" ]]; then
      printf '%s\n' "$source"
      return 0
    fi
  done <<< "$mounts"
}

is_windows() {
  UNAME=$(uname)

  [[ "${UNAME}" != "Linux" ]] && [[ "${UNAME}" != "Darwin" ]]
}

user_config() {
  # check the prompt argument
  if [[ ${1} == '1' ]]
  then
    P='-p'
  else
    P=''
  fi

  echo "SWIM user configuration..."
  echo -e "=========================="

  ENV_FILE="${ROOT_DIR}/swim.env"

  touch "${ENV_FILE}"

  python "${SWIM_USER_CONFIG_DIR_SRC}/swim_user_config/main.py" -c "${SWIM_USER_CONFIG_DIR}/config.json" -o "${ENV_FILE}" ${P}

  if is_windows
  then
    "${DOS2UNIX}" -q "${ENV_FILE}"
  fi

  while read -r LINE; do export "${LINE}"; done < "${ENV_FILE}"

  rm "${ENV_FILE}"
}

data_provision() {
  echo "Data provisioning to Subscription Manager..."
  echo -e "============================================\n"
  compose run --rm subscription-manager-provision
}

start_services() {
  echo "Starting up SWIM..."
  echo -e "===================\n"
  compose up -d web-server subscription-manager swim-adsb swim-explorer
}

stop_services_with_clean() {
  echo "Stopping SWIM..."
  echo -e "================\n"
  compose down
}

stop_services_with_purge() {
  compose down --volumes
}


stop_services() {
  echo "Stopping SWIM..."
  echo -e "================\n"
  compose stop
}

build() {

  echo "Building images..."
  echo -e "==================\n"
  # build the base images upon which the swim services will depend on
  cd "${BASE_DIR}" || exit 1

  docker build --no-cache --force-rm -t swim-base -f Dockerfile . || return

  docker build --no-cache --force-rm -t swim-base.conda -f Dockerfile.conda . || return

  # Build the rest of the images
  compose build --force-rm
}

status() {
  compose ps -a
}

usage() {
  echo -e "Usage: swim.sh [COMMAND] [OPTIONS]\n"
  echo "Commands:"
  echo "    user_config             Generates username/password for all the SWIM related users"
  echo "    user_config --prompt    Prompts for username/password for all the SWIM related users"
  echo "    build                   Builds the SWIM images without removing project data"
  echo "    provision               Provisions the Subscription Manager with initial data (users)"
  echo "    start                   Starts up all the SWIM services"
  echo "    stop                    Stops all the services"
  echo "    stop --clean            Stops all the services and cleans up the containers"
  echo "    stop --purge            Stops all the services and cleans up the containers and the volumes"
  echo "    status                  Displays the status of the SWIM containers"
  echo "    compose [ARGS...]       Runs Docker Compose for this SWIM project"
  echo ""
}

ACTION=${1}

case ${ACTION} in
  build)
    # build the images
    build
    ;;
  start)
    start_services
    ;;
  stop)
    if [[ -n ${2} ]]
    then
      EXTRA=${2}

      case ${EXTRA} in
          --clean)
            stop_services_with_clean
            ;;
          --purge)
            stop_services_with_purge
            ;;
          *)
            echo -e "Invalid argument\n"
            usage
            ;;
        esac
    else
      stop_services
    fi
    ;;
  provision)
    data_provision
    ;;
  status)
    status
    ;;
  user_config)

    if [[ -n ${2} ]]
    then
      EXTRA=${2}

      case ${EXTRA} in
          --prompt)
            user_config 1
            ;;
          *)
            echo -e "Invalid argument\n"
            usage
            ;;
        esac
    else
      user_config 0
    fi
    ;;
  compose)
    shift
    compose "$@"
    ;;
  help)
    usage
    ;;
  *)
    echo -e "Invalid action\n"
    usage
    ;;
esac
