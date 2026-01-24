#!/usr/bin/env python3
"""
Sandbox service CLI and daemon.

Commands:
- start: Start the sandbox service
- stop: Stop the sandbox service
- restart: Restart the sandbox service
- status: Show service status
- stats: Show detailed statistics
- health: Check service health
"""

import sys
import asyncio
import logging
import json
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.security.sandbox_service import (
    SandboxService,
    SandboxServiceConfig,
    run_service_until_interrupted,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)

logger = logging.getLogger(__name__)


async def cmd_start(args):
    """Start the sandbox service"""
    logger.info("Starting sandbox service...")

    try:
        # Run service until interrupted
        await run_service_until_interrupted()

    except KeyboardInterrupt:
        logger.info("Service interrupted")
    except Exception as e:
        logger.error(f"Service failed: {e}")
        return 1

    return 0


async def cmd_status(args):
    """Show service status"""
    # TODO: Implement status check via IPC or HTTP
    print("Status check not yet implemented")
    print("To check if service is running, use: ps aux | grep sandbox_cli")
    return 0


async def cmd_stats(args):
    """Show service statistics"""
    # TODO: Implement stats retrieval via IPC or HTTP
    print("Stats retrieval not yet implemented")
    print("Connect to running service to get statistics")
    return 0


async def cmd_health(args):
    """Check service health"""
    # TODO: Implement health check via IPC or HTTP
    print("Health check not yet implemented")
    print("Connect to running service to check health")
    return 0


async def cmd_test(args):
    """Test the sandbox service (for development)"""
    logger.info("Testing sandbox service...")

    config = SandboxServiceConfig()
    service = SandboxService(config)

    try:
        # Start service
        await service.start()

        # Run test command
        logger.info("Executing test command...")

        result = await service.execute_command(
            command="echo 'Hello from sandbox!'",
            session_id="test-session",
            work_dir="/workspace",
        )

        logger.info(f"Test command result:")
        logger.info(f"  stdout: {result.stdout}")
        logger.info(f"  stderr: {result.stderr}")
        logger.info(f"  returncode: {result.returncode}")
        logger.info(f"  execution_time: {result.execution_time:.2f}s")

        # Get stats
        stats = await service.get_stats()
        logger.info(f"\nService statistics:")
        print(json.dumps(stats, indent=2, default=str))

        # Get health
        health = await service.health_check()
        logger.info(f"\nService health:")
        print(json.dumps(health, indent=2, default=str))

        logger.info("\n✅ Test completed successfully")

    except Exception as e:
        logger.error(f"Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    finally:
        # Stop service
        await service.stop()

    return 0


def main():
    """Main CLI entry point"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Sandbox service management CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Start service
  %(prog)s start

  # Check status
  %(prog)s status

  # Show statistics
  %(prog)s stats

  # Check health
  %(prog)s health

  # Run test
  %(prog)s test
        """,
    )

    parser.add_argument(
        "command",
        choices=["start", "stop", "restart", "status", "stats", "health", "test"],
        help="Command to execute",
    )

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level",
    )

    args = parser.parse_args()

    # Set log level
    logging.getLogger().setLevel(getattr(logging, args.log_level))

    # Execute command
    commands = {
        "start": cmd_start,
        "stop": lambda a: asyncio.run(_not_implemented("stop")),
        "restart": lambda a: asyncio.run(_not_implemented("restart")),
        "status": cmd_status,
        "stats": cmd_stats,
        "health": cmd_health,
        "test": cmd_test,
    }

    try:
        exit_code = asyncio.run(commands[args.command](args))
        sys.exit(exit_code or 0)

    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(130)

    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


async def _not_implemented(command: str):
    """Placeholder for not implemented commands"""
    print(f"Command '{command}' not yet implemented")
    return 1


if __name__ == "__main__":
    main()
